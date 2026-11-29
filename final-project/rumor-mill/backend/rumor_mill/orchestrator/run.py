"""run_investigation: the one entry point the API and the benchmark harness call.

LangGraph holds the stage sequence; each node is a stage from stages.py.
Limits live in code inside the stages, so the graph is just the control flow:

    B1-B3: first_pass -> evaluate -> [debate (B2, B3)] -> adjudicate -> finish
    B0:    single     -> evaluate ->                      single_verdict -> finish
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..events import EventType, InvestigationStarted, VerdictIssued
from ..llm import BudgetExceeded, CostMeter, LLMClient
from ..retrieval import RetrievalAdapter
from ..schemas import AgentRole, InvestigationStatus, RunConfig, Stage, Usage, Verdict
from ..store import Store
from . import stages
from .context import RunContext


class GraphState(TypedDict, total=False):
    # Working memory lives on RunContext (stored records referred to by ID);
    # the graph state only carries what routing needs.
    first_pass_ok: int


@dataclass
class InvestigationResult:
    investigation_id: str
    status: InvestigationStatus
    verdict: Verdict | None
    usage: Usage
    reason: str | None = None


def _build_graph(ctx: RunContext):
    g = StateGraph(GraphState)

    async def first_pass(_: GraphState) -> GraphState:
        if ctx.config.multi_agent:
            await stages.first_pass(ctx)
            return {"first_pass_ok": 2 - len(ctx.failed_agents & {AgentRole.RESEARCH, AgentRole.SKEPTIC})}
        await stages.single_agent_pass(ctx)
        return {"first_pass_ok": 0 if AgentRole.SINGLE in ctx.failed_agents else 1}

    async def evaluate(_: GraphState) -> GraphState:
        await stages.evaluate(ctx)
        return {}

    async def debate(_: GraphState) -> GraphState:
        await stages.debate(ctx)
        return {}

    async def adjudicate(_: GraphState) -> GraphState:
        if ctx.config.multi_agent:
            await stages.adjudicate(ctx)
        else:
            stages.single_agent_verdict(ctx)
        return {}

    def after_first_pass(state: GraphState) -> str:
        if state["first_pass_ok"] == 0:
            ctx.inconclusive_reason = "every first-pass agent failed"
            return END
        return "evaluate"

    def after_evaluate(state: GraphState) -> str:
        if not ctx.config.debate:
            return "adjudicate"
        if state["first_pass_ok"] < 2:
            # One investigator missing: no debate, and the report says which role is missing.
            return "adjudicate"
        return "debate"

    g.add_node("first_pass", first_pass)
    g.add_node("evaluate", evaluate)
    g.add_node("debate", debate)
    g.add_node("adjudicate", adjudicate)
    g.add_edge(START, "first_pass")
    g.add_conditional_edges("first_pass", after_first_pass, ["evaluate", END])
    g.add_conditional_edges("evaluate", after_evaluate, ["debate", "adjudicate"])
    g.add_edge("debate", "adjudicate")
    g.add_edge("adjudicate", END)
    return g.compile()


def _record_skips(ctx: RunContext) -> None:
    """Every stage that didn't run records why (AC-1)."""
    if not ctx.config.debate:
        stages._finished(ctx, Stage.DEBATE, "skipped_by_config")
    elif ctx.failed_agents & {AgentRole.RESEARCH, AgentRole.SKEPTIC}:
        stages._finished(ctx, Stage.DEBATE, "skipped_agent_failed")


async def run_investigation(
    claim: str,
    config: RunConfig,
    retrieval: RetrievalAdapter,
    llm: LLMClient,
    store: Store,
    *,
    investigation_id: str | None = None,
    cost_meter: CostMeter | None = None,
    claim_id: str | None = None,
    original_url: str | None = None,
    claim_date: datetime | None = None,
) -> InvestigationResult:
    """Run one investigation to a lifecycle status. Never leaves it `running`:
    timeouts end inconclusive, cancellation ends cancelled, errors end failed."""
    inv_id = investigation_id or f"inv_{uuid.uuid4().hex[:12]}"
    store.create_investigation(inv_id, claim, config, original_url)
    ctx = RunContext(inv_id, claim, config, store, llm, retrieval, cost_meter=cost_meter, claim_id=claim_id,
                     claim_date=claim_date)
    ctx.emit(EventType.INVESTIGATION_STARTED, AgentRole.ORCHESTRATOR,
             InvestigationStarted(claim=claim, config=config, original_url=original_url))
    ctx.emit(EventType.STATUS_CHANGED, AgentRole.ORCHESTRATOR, {"status": InvestigationStatus.RUNNING})

    def end(status: InvestigationStatus, reason: str | None) -> InvestigationResult:
        store.set_status(inv_id, status, reason, usage=ctx.usage)
        return InvestigationResult(inv_id, status, ctx.verdict if status == InvestigationStatus.COMPLETED else None, ctx.usage, reason)

    graph = _build_graph(ctx)
    try:
        await asyncio.wait_for(graph.ainvoke({}), timeout=config.limits.wall_clock_seconds)
    except TimeoutError:
        ctx.limit_reached(Stage.FINISH, "wall_clock_seconds", config.limits.wall_clock_seconds)
        return end(InvestigationStatus.INCONCLUSIVE, "time limit reached before a valid verdict")
    except asyncio.CancelledError:
        end(InvestigationStatus.CANCELLED, "cancelled by user")
        raise
    except BudgetExceeded as e:
        return end(InvestigationStatus.FAILED, f"spend cap reached: {e}")
    except Exception as e:  # noqa: BLE001 - any crash must still end the run
        return end(InvestigationStatus.FAILED, f"{type(e).__name__}: {e}")

    _record_skips(ctx)
    stages._started(ctx, Stage.FINISH)
    if ctx.verdict is not None:
        store.save_verdict(inv_id, ctx.verdict)
        ctx.emit(EventType.VERDICT_ISSUED,
                 AgentRole.ADJUDICATOR if config.multi_agent else AgentRole.SINGLE,
                 VerdictIssued(verdict=ctx.verdict))
        stages._finished(ctx, Stage.FINISH, "completed")
        return end(InvestigationStatus.COMPLETED, "verdict validated")
    stages._finished(ctx, Stage.FINISH, "no_valid_verdict")
    return end(InvestigationStatus.INCONCLUSIVE, ctx.inconclusive_reason or "no valid verdict")
