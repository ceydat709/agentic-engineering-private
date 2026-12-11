"""Checks on the shared contracts: events, schemas, store, fakes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from rumor_mill.events import PAYLOADS, Event, EventType, StageStarted
from rumor_mill.llm import CostMeter, FakeLLM, FakeLLMExhausted, LLMRequest, Message, Prices
from rumor_mill.llm.fake import always
from rumor_mill.schemas import (
    TERMINAL_STATUSES,
    AdjudicatorOutput,
    AgentRole,
    AgentStepOutput,
    InvestigationStatus,
    OpenStep,
    RunConfig,
    SearchStep,
    Stage,
)
from rumor_mill.store import Store, make_engine

FIXTURE = Path(__file__).parent / "fixtures" / "sample_run.jsonl"


def test_fixture_is_valid_and_covers_every_event_type():
    events = [Event.model_validate(json.loads(line)) for line in FIXTURE.read_text().splitlines()]
    for e in events:
        e.typed_payload()
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))
    assert {e.event_type for e in events} == set(EventType)
    last = events[-1]
    assert last.event_type == EventType.STATUS_CHANGED
    assert last.typed_payload().status in TERMINAL_STATUSES


def test_fixture_is_up_to_date():
    from tests.fixtures.make_sample_run import GRAPH_OUT, build, graph_json

    events = build()
    regenerated = "".join(json.dumps(e, sort_keys=True) + "\n" for e in events)
    assert regenerated == FIXTURE.read_text(), "run: python -m tests.fixtures.make_sample_run"
    assert graph_json(events) == GRAPH_OUT.read_text(), "run: python -m tests.fixtures.make_sample_run"


def test_every_event_type_has_a_payload():
    assert set(PAYLOADS) == set(EventType)


def test_agent_step_parses_by_action():
    step = AgentStepOutput.model_validate({"step": {"action": "search", "query": "x"}}).step
    assert isinstance(step, SearchStep)
    step = AgentStepOutput.model_validate({"step": {"action": "open", "result_id": "r1"}}).step
    assert isinstance(step, OpenStep)
    with pytest.raises(ValidationError):
        AgentStepOutput.model_validate({"step": {"action": "delete_everything"}})


def test_adjudicator_output_is_verdict_or_recheck():
    v = AdjudicatorOutput.model_validate({"output": {"decision": "recheck", "recheck": {"queries": ["q"], "reason": "r"}}})
    assert v.output.decision == "recheck"
    with pytest.raises(ValidationError):  # unknown label
        AdjudicatorOutput.model_validate({"output": {"decision": "verdict", "verdict": {
            "label": "probably_true", "citations": [], "uncertainty": "u"}}})


def test_config_flags():
    assert not RunConfig(config_id="B0").multi_agent
    assert not RunConfig(config_id="B1").debate
    assert RunConfig(config_id="B2").debate and not RunConfig(config_id="B2").source_evaluator
    assert RunConfig().source_evaluator  # app default is B3


@pytest.fixture
def store():
    return Store(make_engine("sqlite://"))


def test_store_sequences_validates_and_notifies(store):
    store.create_investigation("inv1", "claim", RunConfig())
    seen = []
    store.subscribe(seen.append)
    store.append("inv1", EventType.STAGE_STARTED, AgentRole.ORCHESTRATOR, StageStarted(stage=Stage.FIRST_PASS))
    store.append("inv1", EventType.STAGE_STARTED, AgentRole.ORCHESTRATOR, {"stage": "evaluation"})
    with pytest.raises(ValidationError):
        store.append("inv1", EventType.STAGE_STARTED, AgentRole.ORCHESTRATOR, {"stage": "nope"})
    assert [e.sequence for e in store.events("inv1")] == [1, 2]
    assert [e.sequence for e in store.events("inv1", after_sequence=1)] == [2]
    assert [e.sequence for e in seen] == [1, 2]


def test_terminal_status_is_final_and_restart_fails_running(store):
    store.create_investigation("done", "c", RunConfig())
    store.set_status("done", InvestigationStatus.COMPLETED)
    with pytest.raises(ValueError):
        store.set_status("done", InvestigationStatus.FAILED)
    store.create_investigation("live", "c", RunConfig())
    assert store.running_investigation_id() == "live"
    assert store.fail_unfinished() == ["live"]
    assert store.get_investigation("live").status == InvestigationStatus.FAILED
    assert store.events("live")[-1].typed_payload().reason == "backend restarted during run"


def test_fake_llm_records_and_validates():
    fake = FakeLLM({
        AgentRole.RESEARCH: [AgentStepOutput(step=SearchStep(query="a")), {"step": {"action": "bogus"}}],
        AgentRole.SKEPTIC: always(lambda req: AgentStepOutput(step=SearchStep(query=req.text()[-3:]))),
    })
    req = lambda agent, text: LLMRequest(agent, "inv", (Message("user", text),), AgentStepOutput)  # noqa: E731
    run = lambda r: asyncio.run(fake.complete(r, AgentStepOutput))  # noqa: E731
    assert run(req(AgentRole.RESEARCH, "hi")).parsed.step.query == "a"
    with pytest.raises(ValidationError):
        run(req(AgentRole.RESEARCH, "hi"))
    with pytest.raises(FakeLLMExhausted):
        run(req(AgentRole.RESEARCH, "hi"))
    for _ in range(5):
        assert run(req(AgentRole.SKEPTIC, "xyz")).parsed.step.query == "xyz"
    assert len(fake.calls_for(AgentRole.RESEARCH)) == 3


def test_cost_meter_cap():
    meter = CostMeter(Prices(input_per_mtok=1.0, output_per_mtok=2.0), cap_usd=0.01)
    meter.check()
    meter.charge(5_000, 2_500)  # 0.005 + 0.005
    assert meter.exhausted
    with pytest.raises(Exception):
        meter.check()
