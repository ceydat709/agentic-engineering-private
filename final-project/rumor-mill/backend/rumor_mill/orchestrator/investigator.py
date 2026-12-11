"""The step loop for agents that retrieve (Research, Skeptic, Single).

Each model call returns one step (search, open, finish). Code runs it,
enforces the limits, and feeds back the result as delimited data. An agent
sees only its own searches and documents plus whatever shared context the
orchestrator chooses to pass (nothing, during the first pass: FR-3).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..agents.prompts import system_prompt
from ..checks.hard import find_span
from ..events import DocumentRetrieved, EventType, EvidenceAdded, SearchHit, SearchIssued
from ..llm import Message
from ..redact import redact
from ..retrieval import RetrievalError, SearchResult
from ..schemas import (
    AgentRole,
    AgentStepOutput,
    Evidence,
    EvidenceCandidate,
    FinishStep,
    FirstPassResult,
    OpenStep,
    PassageLocation,
    SearchStep,
    Stage,
)
from .context import DOC_CHARS_FOR_MODEL, AgentError, RunContext, fence


@dataclass
class StepBudget:
    searches: int
    documents: int
    search_limit: str  # Limits field name, for limit_reached events
    document_limit: str


@dataclass
class InvestigatorState:
    """What one agent has seen in this stage. Never shared during first pass."""

    results: dict[str, SearchResult] = field(default_factory=dict)
    opened_sources: set[str] = field(default_factory=set)


def _hits_block(query: str, results: list[SearchResult]) -> str:
    rows = [
        {"result_id": r.result_id, "title": r.title, "url": r.url or r.benchmark_doc_id, "snippet": r.snippet}
        for r in results
    ]
    return f'<search_results query={json.dumps(fence(query))}>\n{fence(json.dumps(rows, indent=1))}\n</search_results>'


async def _search(ctx: RunContext, agent: AgentRole, stage: Stage, query: str, st: InvestigatorState) -> str:
    try:
        results = await ctx.retrieval.search(query, claim_id=ctx.claim_id)
    except RetrievalError as e:
        return f"Search failed: {redact(str(e))}. Try a different query or finish."
    for r in results:
        st.results[r.result_id] = r
    ctx.usage.searches += 1
    ctx.emit(EventType.SEARCH_ISSUED, agent, SearchIssued(
        stage=stage, query=query,
        hits=[SearchHit(result_id=r.result_id, title=r.title, url=r.url, benchmark_doc_id=r.benchmark_doc_id, snippet=r.snippet) for r in results],
    ))
    return _hits_block(query, results) if results else f"No results for {json.dumps(query)}."


async def _open(ctx: RunContext, agent: AgentRole, stage: Stage, result_id: str, st: InvestigatorState) -> str:
    result = st.results.get(result_id)
    if result is None:
        return f"Unknown result_id {json.dumps(result_id)}. You can only open results from your own searches."
    try:
        doc = await ctx.retrieval.open(result)
    except RetrievalError as e:
        doc, err = None, redact(str(e))
    else:
        err = "document unavailable"
    if doc is None:
        return f"Could not open {result_id}: {err}."
    source, _ = ctx.register_document(doc)
    st.opened_sources.add(source.id)
    ctx.usage.documents += 1
    ctx.emit(EventType.DOCUMENT_RETRIEVED, agent, DocumentRetrieved(stage=stage, result_id=result_id, source=source))
    text = doc.text[:DOC_CHARS_FOR_MODEL]
    more = "\n[document truncated for length]" if len(doc.text) > DOC_CHARS_FOR_MODEL else ""
    return (
        f'<retrieved_document source_id="{source.id}" title={json.dumps(fence(doc.title or ""))} untrusted="true">\n'
        f"{fence(text)}{more}\n</retrieved_document>"
    )


def locate(content: str, quote: str, source_row) -> PassageLocation:
    """Where the quote sits, computed by code (agents' own location claims are
    ignored). Matched like the hard check (whitespace and typographic quotes
    normalized), so every quote that passes the check gets a location.
    Benchmark documents are one sentence per line (the adapter contract in
    retrieval/base.py), so the line number is the sentence ID that the FEVER
    evidence score needs; sentence_id is the first sentence the quote covers,
    and spanned_sentences gives all of them."""
    source = source_row[0] if source_row else None
    page_id = source.benchmark_doc_id if source else None
    span = find_span(content, quote)
    if span is None:
        # A fabricated quote; the hard checks will exclude it.
        return PassageLocation(page_id=page_id)
    start, end = span
    sentence_id = content.count("\n", 0, start) if page_id else None
    return PassageLocation(page_id=page_id, sentence_id=sentence_id, char_start=start, char_end=end)


def spanned_sentences(content: str, loc: PassageLocation) -> list[int]:
    """Every sentence (line) a located quote covers, for benchmark documents.
    A quote may run across a line break, and FEVER gold groups can need both."""
    if loc.sentence_id is None or loc.char_start is None or loc.char_end is None:
        return [] if loc.sentence_id is None else [loc.sentence_id]
    last = content.count("\n", 0, max(loc.char_end - 1, loc.char_start))
    return list(range(loc.sentence_id, last + 1))


def record_candidates(
    ctx: RunContext, agent: AgentRole, stage: Stage, candidates: list[EvidenceCandidate], opened: set[str]
) -> tuple[list[str], int]:
    """Turn candidates into stored Evidence with code-assigned IDs. A candidate
    citing a document this agent didn't open is dropped (it has nothing to
    check the quote against). Returns (new evidence IDs, dropped count)."""
    ids, dropped = [], 0
    for c in candidates:
        if c.source_id not in opened:
            dropped += 1
            continue
        content = ctx.content(c.source_id) or ""
        loc = locate(content, c.quote, ctx.store.get_source(ctx.investigation_id, c.source_id))
        ev = Evidence(
            id=ctx.new_evidence_id(), source_id=c.source_id, quote=c.quote, location=loc,
            stance=c.stance, retrieved_by=agent, stage=stage, note=c.note,
        )
        ctx.store.save_evidence(ctx.investigation_id, ev)
        ctx.evidence_ids.append(ev.id)
        ctx.emit(EventType.EVIDENCE_ADDED, agent, EvidenceAdded(evidence=ev))
        ids.append(ev.id)
    return ids, dropped


async def run_investigator(
    ctx: RunContext,
    agent: AgentRole,
    stage: Stage,
    task: str,
    budget: StepBudget,
    *,
    shared_context: str | None = None,
    seed_queries: list[str] = (),
    reserved: bool = False,
) -> tuple[FirstPassResult, list[str]]:
    """Run one agent's step loop. Returns its result (position.evidence_ids
    filled in by code) and the IDs of the evidence it added."""
    st = InvestigatorState()
    searches, documents = budget.searches, budget.documents
    user = [f"<claim>{fence(ctx.claim)}</claim>", task]
    if shared_context:
        user.append(shared_context)
    # Follow-up queries requested in debate are run by code, within the cap.
    for q in seed_queries:
        if not ctx.retrieval_open(stage):
            break
        user.append(await _search(ctx, agent, stage, q, st))
    messages = [Message("system", system_prompt(agent, ctx.config)), Message("user", "\n\n".join(user))]

    violations = 0
    max_calls = budget.searches + budget.documents + 4
    for _ in range(max_calls):
        can_search = searches > 0 and ctx.retrieval_open(stage)
        can_open = documents > 0 and ctx.retrieval_open(stage)
        status = f"Budget left: {searches if can_search else 0} searches, {documents if can_open else 0} documents."
        if not (can_search or can_open):
            status += " You must return a finish step now."
        out = await ctx.call(agent, messages + [Message("user", status)], AgentStepOutput, stage, reserved=reserved)
        step = out.step
        messages.append(Message("assistant", out.model_dump_json()))

        if isinstance(step, FinishStep):
            result = step.result
            ids, dropped = record_candidates(ctx, agent, stage, result.evidence, st.opened_sources)
            if dropped:
                result.open_questions.append(f"{dropped} quote(s) dropped: they cited documents this agent did not open.")
            result.position.evidence_ids = ids
            return result, ids

        if isinstance(step, SearchStep):
            if not can_search:
                if searches <= 0:
                    ctx.limit_reached(stage, budget.search_limit, budget.searches)
                violations += 1
                reply = "Search not allowed: limit reached."
            else:
                searches -= 1
                reply = await _search(ctx, agent, stage, step.query, st)
                if searches == 0:
                    ctx.limit_reached(stage, budget.search_limit, budget.searches)
        else:
            assert isinstance(step, OpenStep)
            if not can_open:
                if documents <= 0:
                    ctx.limit_reached(stage, budget.document_limit, budget.documents)
                violations += 1
                reply = "Open not allowed: limit reached."
            else:
                documents -= 1
                reply = await _open(ctx, agent, stage, step.result_id, st)
                if documents == 0:
                    ctx.limit_reached(stage, budget.document_limit, budget.documents)
        if violations > 2:
            raise AgentError(f"{agent} kept requesting retrieval after its limit")
        messages.append(Message("user", reply))
    raise AgentError(f"{agent} did not finish within {max_calls} steps")
