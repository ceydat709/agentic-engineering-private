"""Workers the control plane dispatches to. Every worker returns the same
WorkerResult, and every document a worker's tools retrieved is handed to the
control plane as an artifact, so the fan-in gate can check quotes against what
was actually retrieved instead of trusting the worker.

Two kinds:
- RumorMillWorker: the team's harness (LangGraph orchestrator, config B4 by default).
- AgentsSdkWorker (production.py): a single fact-checking agent run by the OpenAI
  Agents SDK, a production agent harness.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from ..agents.prompts import PROMPT_VERSIONS
from ..llm import LLMClient
from ..llm.cost import CostMeter, Prices
from ..orchestrator import run_investigation
from ..retrieval.base import RetrievalAdapter
from ..schemas import ConfigId, InvestigationStatus, RunConfig, VerdictLabel
from ..store import Store

OVERRULED = "overruled both investigators"


class Citation(BaseModel):
    source_ref: str  # an artifact this worker's tools saved
    quote: str


class WorkerUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class WorkerResult(BaseModel):
    worker: str
    status: Literal["succeeded", "inconclusive"]
    label: VerdictLabel | None = None
    citations: list[Citation] = Field(default_factory=list)
    rationale: str = ""
    usage: WorkerUsage = Field(default_factory=WorkerUsage)
    flags: list[str] = Field(default_factory=list)  # e.g. adjudicator_overruled
    trace_ref: str | None = None                     # investigation ID or run ID, to inspect the run


class WorkerError(RuntimeError):
    """The worker failed without a result. Its partial spend, if any, is in `usage`."""

    def __init__(self, message: str, usage: WorkerUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage or WorkerUsage()


class ArtifactSink(Protocol):
    def __call__(self, source_ref: str, text: str, *, url: str | None = None, title: str | None = None) -> None: ...


class Worker(Protocol):
    kind: str

    async def run(self, job: dict[str, Any], save_artifact: ArtifactSink) -> WorkerResult: ...


RetrievalFactory = Callable[[dict[str, Any]], RetrievalAdapter]


def claim_date(job: dict[str, Any]) -> datetime | None:
    if not job.get("claim_date"):
        return None
    d = datetime.fromisoformat(job["claim_date"])
    return d if d.tzinfo else d.replace(tzinfo=UTC)


class RumorMillWorker:
    """The team's harness: one full Rumor Mill investigation per job."""

    kind = "rumor_mill"

    def __init__(self, llm_factory: Callable[[], LLMClient], retrieval_factory: RetrievalFactory, store: Store,
                 *, config_id: ConfigId = ConfigId.B4, prices: Prices | None = None) -> None:
        self.llm_factory, self.retrieval_factory, self.store = llm_factory, retrieval_factory, store
        self.config_id, self.prices = config_id, prices

    async def run(self, job: dict[str, Any], save_artifact: ArtifactSink) -> WorkerResult:
        inv_id = f"{job['id']}-rm-{uuid.uuid4().hex[:6]}"
        meter = CostMeter(self.prices) if self.prices else None
        config = RunConfig(config_id=self.config_id, prompt_version=PROMPT_VERSIONS[self.config_id])
        res = await run_investigation(job["claim"], config, self.retrieval_factory(job), self.llm_factory(),
                                      self.store, investigation_id=inv_id, cost_meter=meter,
                                      claim_id=job.get("claim_id"), claim_date=claim_date(job))
        usage = WorkerUsage(input_tokens=res.usage.input_tokens, output_tokens=res.usage.output_tokens,
                            cost_usd=res.usage.cost_usd)
        if res.status == InvestigationStatus.INCONCLUSIVE:
            return WorkerResult(worker=self.kind, status="inconclusive", usage=usage, trace_ref=inv_id,
                                rationale=res.reason or "no valid verdict")
        if res.status != InvestigationStatus.COMPLETED or res.verdict is None:
            raise WorkerError(f"investigation {inv_id} ended {res.status}: {res.reason}", usage)

        citations: list[Citation] = []
        for ev_id in res.verdict.citations:
            ev = self.store.get_evidence(inv_id, ev_id)
            src = ev and self.store.get_source(inv_id, ev.source_id)
            if not ev or not src:
                continue
            source, content = src
            ref = f"{inv_id}:{source.id}"
            # Copied from the worker's store by control-plane code; the model never writes artifacts.
            save_artifact(ref, content, url=source.url or source.benchmark_doc_id, title=source.title)
            citations.append(Citation(source_ref=ref, quote=ev.quote))
        flags = ["adjudicator_overruled"] if any(OVERRULED in q for q in res.verdict.qualifications) else []
        return WorkerResult(worker=self.kind, status="succeeded", label=res.verdict.label, citations=citations,
                            rationale=res.verdict.uncertainty or "; ".join(res.verdict.qualifications),
                            usage=usage, flags=flags, trace_ref=inv_id)
