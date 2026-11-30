"""RunContext: everything one investigation needs, plus the only write path.

Agents never touch the store, retrieval, or each other. They return
structured output; code in this package validates it, enforces limits, and
writes events through RunContext.emit().
"""

from __future__ import annotations

import itertools
import re
import time
from datetime import UTC, datetime
from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..checks import canonical_url, content_hash
from ..events import EventType, LimitReached, _Payload
from ..llm import CostMeter, InvalidOutput, LLMClient, LLMRequest, Message
from ..retrieval import Document, RetrievalAdapter
from ..schemas import AgentRole, DebateMessage, Evidence, Position, Verdict, RunConfig, Source, Stage, Usage
from ..store import Store

T = TypeVar("T", bound=BaseModel)

DOC_CHARS_FOR_MODEL = 12_000  # model sees at most this much of a document; checks use all of it

_BLOCK_TAG = re.compile(r"<(/?)(retrieved_document|evidence|peer_message|search_results|claim|your_position)\b", re.I)


def fence(untrusted: str) -> str:
    """Escape our own block tags inside untrusted text, so a page can't close
    its data block early and pose as instructions (AC-7)."""
    return _BLOCK_TAG.sub(lambda m: f"&lt;{m.group(1)}{m.group(2)}", untrusted)


class AgentError(RuntimeError):
    """An agent produced invalid output twice (after one repair attempt)."""


class BudgetExhausted(RuntimeError):
    """The non-reserved token budget is used up; move to adjudication."""


@dataclass
class RunContext:
    investigation_id: str
    claim: str
    config: RunConfig
    store: Store
    llm: LLMClient
    retrieval: RetrievalAdapter
    cost_meter: CostMeter | None = None
    claim_id: str | None = None  # benchmark claim ID, scopes per-claim stores
    claim_date: datetime | None = None  # when the claim was made, if known (recency, FR-12)
    started: float = field(default_factory=time.monotonic)
    usage: Usage = field(default_factory=Usage)

    positions: dict[AgentRole, Position] = field(default_factory=dict)
    evidence_ids: list[str] = field(default_factory=list)
    evaluated_ids: set[str] = field(default_factory=set)
    debate_message_ids: list[str] = field(default_factory=list)
    open_questions: dict[AgentRole, list[str]] = field(default_factory=dict)
    debate_log: list[tuple[int, str, DebateMessage]] = field(default_factory=list)
    failed_agents: set[AgentRole] = field(default_factory=set)
    verdict: Verdict | None = None
    inconclusive_reason: str | None = None

    _source_keys: dict[str, str] = field(default_factory=dict)
    _source_ids: itertools.count = field(default_factory=lambda: itertools.count(1))
    _evidence_seq: itertools.count = field(default_factory=lambda: itertools.count(1))
    _message_seq: itertools.count = field(default_factory=lambda: itertools.count(1))
    _limits_hit: set[str] = field(default_factory=set)

    # -- events -------------------------------------------------------------

    def emit(self, event_type: EventType, agent: AgentRole, payload: _Payload | dict) -> None:
        self.store.append(self.investigation_id, event_type, agent, payload)

    def limit_reached(self, stage: Stage, limit: str, value: int | float) -> None:
        key = f"{stage}:{limit}"
        if key not in self._limits_hit:  # one event per limit per stage
            self._limits_hit.add(key)
            self.emit(EventType.LIMIT_REACHED, AgentRole.ORCHESTRATOR, LimitReached(stage=stage, limit=limit, value=value))

    # -- time and token budgets ----------------------------------------------

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def retrieval_open(self, stage: Stage) -> bool:
        if self.elapsed() >= self.config.limits.retrieval_cutoff_seconds:
            self.limit_reached(stage, "retrieval_cutoff_seconds", self.config.limits.retrieval_cutoff_seconds)
            return False
        return True

    @property
    def tokens_used(self) -> int:
        return self.usage.input_tokens + self.usage.output_tokens

    def non_reserved_left(self) -> float:
        cap = self.config.limits.token_cap
        if cap is None:
            return float("inf")
        return cap * (1 - self.config.limits.adjudication_reserve_fraction) - self.tokens_used

    # -- model calls ----------------------------------------------------------

    async def call(
        self,
        agent: AgentRole,
        messages: list[Message],
        response_model: type[T],
        stage: Stage,
        *,
        reserved: bool = False,
    ) -> T:
        """One model call with one repair attempt. Non-adjudication calls stop
        when the non-reserved budget is gone, so the Adjudicator always has
        its reserve (FR-17)."""
        if not reserved and self.non_reserved_left() <= 0:
            self.limit_reached(stage, "token_cap", self.config.limits.token_cap or 0)
            raise BudgetExhausted(stage)
        if reserved and self.config.limits.token_cap is not None and self.tokens_used >= self.config.limits.token_cap:
            self.limit_reached(stage, "token_cap", self.config.limits.token_cap)
            raise BudgetExhausted(stage)
        if self.cost_meter is not None:
            self.cost_meter.check()
        attempt = list(messages)
        for tries in range(2):
            req = LLMRequest(agent, self.investigation_id, tuple(attempt), response_model)
            try:
                resp = await self.llm.complete(req, response_model)
            except (InvalidOutput, ValidationError) as e:
                if isinstance(e, InvalidOutput):  # the call was made: its tokens count
                    self._charge(e.usage)
                if tries == 1:
                    ve = e.error if isinstance(e, InvalidOutput) else e
                    errs = ve.errors() if isinstance(ve, ValidationError) else []
                    detail = (f"{'.'.join(map(str, errs[0]['loc']))}: {errs[0]['msg']}" if errs else str(ve))[:200]
                    raise AgentError(f"{agent} returned invalid {response_model.__name__} twice: {detail}") from e
                attempt = attempt + [
                    Message("user", f"Your last output did not match the required schema:\n{e}\nReturn valid output only.")
                ]
                continue
            self._charge(resp.usage)
            return resp.parsed
        raise AssertionError("unreachable")

    def _charge(self, u: Usage) -> None:
        cost = u.cost_usd
        if self.cost_meter is not None:
            cost = self.cost_meter.charge(u.input_tokens, u.output_tokens)
        self.usage = self.usage + Usage(input_tokens=u.input_tokens, output_tokens=u.output_tokens, cost_usd=cost)

    # -- sources and evidence ---------------------------------------------------

    def register_document(self, doc: Document) -> tuple[Source, bool]:
        """Store a retrieved document as a Source. The same document opened
        twice (same canonical URL, benchmark ID, or content) keeps one ID."""
        canon = doc.canonical_url or canonical_url(doc.url)
        digest = content_hash(doc.text)
        keys = [k for k in (canon, doc.benchmark_doc_id and f"bench:{doc.benchmark_doc_id}", f"hash:{digest}") if k]
        for k in keys:
            if k in self._source_keys:
                found = self.store.get_source(self.investigation_id, self._source_keys[k])
                if found:
                    return found[0], False
        source = Source(
            id=f"src_{next(self._source_ids)}",
            url=doc.url,
            benchmark_doc_id=doc.benchmark_doc_id,
            canonical_url=canon,
            title=doc.title,
            published_at=doc.published_at,
            retrieved_at=datetime.now(UTC),
            content_hash=digest,
        )
        for k in keys:
            self._source_keys[k] = source.id
        self.store.save_source(self.investigation_id, source, doc.text)
        return source, True

    def new_evidence_id(self) -> str:
        return f"ev_{next(self._evidence_seq)}"

    def new_message_id(self) -> str:
        return f"msg_{next(self._message_seq)}"

    def evidence(self, ids: list[str] | None = None) -> list[Evidence]:
        wanted = self.evidence_ids if ids is None else ids
        out = []
        for i in wanted:
            e = self.store.get_evidence(self.investigation_id, i)
            if e is not None:
                out.append(e)
        return out

    def content(self, source_id: str) -> str | None:
        found = self.store.get_source(self.investigation_id, source_id)
        return None if found is None or not found[0].available else found[1]
