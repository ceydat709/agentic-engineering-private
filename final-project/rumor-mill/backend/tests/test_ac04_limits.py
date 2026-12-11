"""AC-4 (target: fake): limits hold against agents that always want more, and
the Adjudicator still runs when other stages exhaust their budgets."""

from __future__ import annotations

import pytest

from rumor_mill.events import EventType
from rumor_mill.llm import FakeLLM
from rumor_mill.llm.fake import always
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import AgentRole, InvestigationStatus, Limits, RunConfig, Usage
from rumor_mill.store import Store, make_engine
from tests.fakes import adjudicator, agent, debater, default_corpus, default_llm, investigator

GREEDY_SEARCH = {"step": {"action": "search", "query": "visible myth follow more"}}


def greedy(req):
    """Search forever; open whenever searching is refused; finish only when forced."""
    last = req.messages[-1].content
    if "must return a finish step" in last:
        return investigator("x", "refutes", "refuted")(req)
    if "Budget left: 0 searches" in last:
        import re
        ids = re.findall(r'"result_id": "([^"]+)"', req.text())
        return {"step": {"action": "open", "result_id": ids[-1] if ids else "nope"}}
    return GREEDY_SEARCH


async def run(llm, limits=None, config_id="B3"):
    store = Store(make_engine("sqlite://"))
    corpus = default_corpus()
    res = await run_investigation("claim", RunConfig(config_id=config_id, limits=limits or Limits()), corpus, llm, store)
    return store, res, corpus


def searches_by(store, inv, agent_role, stage):
    return sum(1 for e in store.events(inv) if e.event_type == EventType.SEARCH_ISSUED
               and e.agent_id == agent_role and e.payload["stage"] == stage)


async def test_greedy_agents_respect_every_limit():
    llm = default_llm(**{
        AgentRole.RESEARCH: agent(greedy, debater(["follow_up_search"])),
        AgentRole.SKEPTIC: agent(greedy, debater(["challenge"])),
        AgentRole.ADJUDICATOR: always({"output": {"decision": "recheck", "recheck": {"queries": ["follow a", "follow b", "follow c"], "reason": "more"}}}),
    })
    lim = Limits()
    store, res, _ = await run(llm)
    inv = res.investigation_id
    for role in (AgentRole.RESEARCH, AgentRole.SKEPTIC):
        assert searches_by(store, inv, role, "first_pass") == lim.first_pass_searches
        docs = sum(1 for e in store.events(inv) if e.event_type == EventType.DOCUMENT_RETRIEVED
                   and e.agent_id == role and e.payload["stage"] == "first_pass")
        assert docs <= lim.first_pass_documents
    rounds = {e.payload["round"] for e in store.events(inv) if e.event_type == EventType.DEBATE_MESSAGE}
    assert rounds == {1, 2}  # never a third
    per_round = {}
    for e in store.events(inv):
        if e.event_type == EventType.SEARCH_ISSUED and e.payload["stage"] == "debate":
            per_round[e.agent_id] = per_round.get(e.agent_id, 0) + 1
    assert all(n <= lim.debate_followup_searches * lim.debate_rounds for n in per_round.values())
    rechecks = [e for e in store.events(inv) if e.event_type == EventType.RECHECK_REQUESTED]
    assert len(rechecks) == 1
    assert searches_by(store, inv, AgentRole.RESEARCH, "recheck") <= lim.recheck_searches
    hit = {e.payload["limit"] for e in store.events(inv) if e.event_type == EventType.LIMIT_REACHED}
    assert {"first_pass_searches", "debate_rounds", "debate_followup_searches", "rechecks"} <= hit
    # Adjudicator kept asking for rechecks after its one was used: run ends inconclusive, not stuck.
    assert res.status == InvestigationStatus.INCONCLUSIVE


async def test_adjudicator_runs_on_reserve_when_budget_is_exhausted():
    # Each call costs 150 tokens. Cap 1000 with a 20% reserve leaves 800 for everything else,
    # which greedy investigators burn through; the Adjudicator must still be called.
    llm = default_llm(**{
        AgentRole.RESEARCH: agent(greedy, debater(["challenge"])),
        AgentRole.SKEPTIC: agent(greedy, debater(["challenge"])),
    })
    store, res, _ = await run(llm, Limits(token_cap=1000))
    assert any(c.agent == AgentRole.ADJUDICATOR for c in llm.calls)
    hit = [e.payload for e in store.events(res.investigation_id) if e.event_type == EventType.LIMIT_REACHED]
    assert any(h["limit"] == "token_cap" for h in hit)
    assert res.status in (InvestigationStatus.COMPLETED, InvestigationStatus.INCONCLUSIVE)
    # No call beyond the reserve except the adjudicator's own
    assert res.usage.input_tokens + res.usage.output_tokens <= 1000 + 150


async def test_retrieval_cutoff_stops_new_retrieval():
    llm = default_llm(**{AgentRole.RESEARCH: agent(greedy), AgentRole.SKEPTIC: agent(greedy)})
    store, res, corpus = await run(llm, Limits(retrieval_cutoff_seconds=0))
    assert corpus.queries == []
    hit = {e.payload["limit"] for e in store.events(res.investigation_id) if e.event_type == EventType.LIMIT_REACHED}
    assert "retrieval_cutoff_seconds" in hit


async def test_wall_clock_ends_inconclusive():
    import asyncio

    async def slow(req, model):
        await asyncio.sleep(5)

    llm = FakeLLM()
    llm.complete = slow  # type: ignore[method-assign]
    store, res, _ = await run(llm, Limits(wall_clock_seconds=1))
    assert res.status == InvestigationStatus.INCONCLUSIVE and "time limit" in res.reason
    assert store.get_investigation(res.investigation_id).status == "inconclusive"


_ = (Usage, adjudicator)


async def test_invalid_replies_still_count_toward_spend():
    """Found in the Nov 29 smoke test: a run whose replies all failed validation
    reported 0 tokens and $0, so the spend cap never saw those calls."""
    from pydantic import ValidationError

    from rumor_mill.llm import CostMeter, InvalidOutput, Prices
    from rumor_mill.schemas import AgentStepOutput

    class Garbage:
        async def complete(self, request, response_model):
            try:
                AgentStepOutput.model_validate_json('{"step": {"action": "fly"}}')
            except ValidationError as e:
                raise InvalidOutput(e, Usage(input_tokens=1000, output_tokens=100)) from e

    meter = CostMeter(Prices(input_per_mtok=1.0, output_per_mtok=10.0), cap_usd=5.0)
    store = Store(make_engine("sqlite://"))
    res = await run_investigation("claim", RunConfig(config_id="B0"), default_corpus(), Garbage(), store, cost_meter=meter)
    assert res.status == InvestigationStatus.INCONCLUSIVE
    status = [e for e in store.events(res.investigation_id) if e.event_type == EventType.STATUS_CHANGED][-1]
    assert status.payload["usage"]["input_tokens"] == 2000  # the call and its one repair
    assert meter.spent_usd == pytest.approx(2 * (0.001 + 0.001))
    failed = [e for e in store.events(res.investigation_id) if e.event_type == EventType.AGENT_FAILED]
    assert failed and "fly" in failed[0].payload["error"]
