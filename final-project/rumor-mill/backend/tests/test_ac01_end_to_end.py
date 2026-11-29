"""AC-1 (target: fake): a claim runs from submission to a cited verdict, every
stage runs or records why not, and the run ends with a lifecycle status."""

from __future__ import annotations

import pytest

from rumor_mill.events import EventType
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import AgentRole, InvestigationStatus, RunConfig
from rumor_mill.store import Store, make_engine
from tests.fakes import agent, debater, default_corpus, default_llm, dump, event_types, investigator
from rumor_mill.llm.fake import always

CLAIM = "The Great Wall of China is visible from space with the naked eye."


@pytest.fixture
def store():
    return Store(make_engine("sqlite://"))


def stage_trace(store, inv):
    return [
        (e.event_type.split("_")[1], e.payload["stage"], e.payload.get("round"), e.payload.get("reason"))
        for e in store.events(inv)
        if e.event_type in (EventType.STAGE_STARTED, EventType.STAGE_FINISHED)
    ]


async def test_b3_full_run(store):
    llm = default_llm(**{
        AgentRole.RESEARCH: agent(investigator("great wall visible space", "refutes", "refuted"), debater(["challenge", "none"])),
    })
    res = await run_investigation(CLAIM, RunConfig(), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.COMPLETED, dump(store, res.investigation_id)
    assert res.verdict.label == "refuted" and res.verdict.citations

    types = event_types(store, res.investigation_id)
    assert types[0] == EventType.INVESTIGATION_STARTED
    assert types[-1] == EventType.STATUS_CHANGED
    assert EventType.VERDICT_ISSUED in types
    trace = stage_trace(store, res.investigation_id)
    stages_run = [t[1] for t in trace if t[0] == "started"]
    assert stages_run[:2] == ["first_pass", "evaluation"]
    assert "debate" in stages_run and stages_run[-2:] == ["adjudication", "finish"]
    # round 1 had a challenge; round 2 nobody challenged -> early stop
    assert ("finished", "debate", 2, "no_new_challenges") in trace
    # every event validates against its payload model
    for e in store.events(res.investigation_id):
        e.typed_payload()
    assert store.get_investigation(res.investigation_id).verdict["label"] == "refuted"
    assert res.usage.input_tokens > 0


@pytest.mark.parametrize("config_id", ["B0", "B1", "B2", "B3"])
async def test_every_config_completes(store, config_id):
    llm = default_llm()
    res = await run_investigation(CLAIM, RunConfig(config_id=config_id), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.COMPLETED, dump(store, res.investigation_id)
    agents_called = {c.agent for c in llm.calls}
    trace = stage_trace(store, res.investigation_id)
    if config_id == "B0":
        assert agents_called == {AgentRole.SINGLE}
    else:
        assert AgentRole.SINGLE not in agents_called
    assert (AgentRole.SOURCE_EVALUATOR in agents_called) == (config_id == "B3")
    if config_id in ("B0", "B1"):
        assert ("finished", "debate", None, "skipped_by_config") in trace


async def test_one_investigator_fails_run_continues_without_debate(store):
    llm = default_llm(**{AgentRole.SKEPTIC: always({"step": {"action": "bogus"}})})
    res = await run_investigation(CLAIM, RunConfig(), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.COMPLETED
    trace = stage_trace(store, res.investigation_id)
    assert ("finished", "debate", None, "skipped_agent_failed") in trace
    failed = [e for e in store.events(res.investigation_id) if e.event_type == EventType.AGENT_FAILED]
    assert failed and failed[0].agent_id == AgentRole.SKEPTIC


async def test_both_investigators_fail_is_inconclusive(store):
    bad = always({"step": {"action": "bogus"}})
    llm = default_llm(**{AgentRole.SKEPTIC: bad, AgentRole.RESEARCH: bad})
    res = await run_investigation(CLAIM, RunConfig(), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.INCONCLUSIVE
    assert "every first-pass agent failed" in res.reason
