"""B4 (target: fake): the improvement-round config. B3 + v3 prompts (question-driven
Research, a Skeptic that searches differently) + the consensus guard on the
Adjudicator. B0-B3 must be unchanged."""

from __future__ import annotations

import pytest

from rumor_mill.agents.prompts import DEBATE_INSTRUCTIONS, PROMPT_VERSIONS, SYSTEM, SYSTEM_V3, debate_instructions
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import AgentRole, ConfigId, InvestigationStatus, RunConfig
from rumor_mill.store import Store, make_engine
from tests.fakes import adjudicator, agent, debater, default_corpus, default_llm, dump, investigator

CLAIM = "The Great Wall of China is visible from space with the naked eye."
OVERRULED = "overruled both investigators"


@pytest.fixture
def store():
    return Store(make_engine("sqlite://"))


async def run(store, config, **script):
    llm = default_llm(**script)
    res = await run_investigation(CLAIM, RunConfig(config_id=config), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.COMPLETED, dump(store, res.investigation_id)
    return res, llm


def test_only_b4_uses_v3_prompts():
    assert PROMPT_VERSIONS[ConfigId.B4] == "v3.1"
    assert all(PROMPT_VERSIONS[c] == "v2" for c in (ConfigId.B0, ConfigId.B1, ConfigId.B2, ConfigId.B3))
    for role in (AgentRole.SINGLE, AgentRole.SOURCE_EVALUATOR, AgentRole.CLAIM_EXTRACTOR):
        assert SYSTEM_V3[role] == SYSTEM[role]  # roles the round didn't touch


def test_b4_is_b3_plus_the_guard():
    b3, b4 = RunConfig(config_id=ConfigId.B3), RunConfig(config_id=ConfigId.B4)
    assert (b4.multi_agent, b4.debate, b4.source_evaluator) == (b3.multi_agent, b3.debate, b3.source_evaluator)
    assert b4.consensus_guard and not b3.consensus_guard


async def test_b4_agents_get_v3_prompts_and_b3_agents_do_not(store):
    _, llm4 = await run(store, ConfigId.B4)
    _, llm3 = await run(store, ConfigId.B3)
    research4 = llm4.calls_for(AgentRole.RESEARCH)[0].messages[0].content
    skeptic4 = llm4.calls_for(AgentRole.SKEPTIC)[0].messages[0].content
    assert "Verification questions" in research4 and "search DIFFERENTLY" in skeptic4
    assert "that label is your default" in llm4.calls_for(AgentRole.ADJUDICATOR)[0].messages[0].content
    assert llm3.calls_for(AgentRole.RESEARCH)[0].messages[0].content == SYSTEM[AgentRole.RESEARCH]


def test_v3_1_hedges_need_a_reason_in_prompts_and_debate():
    for role in (AgentRole.RESEARCH, AgentRole.SKEPTIC, AgentRole.ADJUDICATOR):
        assert "Hedging needs a reason" in SYSTEM_V3[role] and "Hedging needs a reason" not in SYSTEM[role]
    b4 = debate_instructions(RunConfig(config_id=ConfigId.B4))
    assert "an approximate figure exactly is not such a reason" in b4
    assert debate_instructions(RunConfig(config_id=ConfigId.B3)) == DEBATE_INSTRUCTIONS
    b4.format(round=1, max_rounds=2, target="skeptic", followups=2)  # still a valid template


async def test_b4_debaters_get_the_revision_rule(store):
    _, llm = await run(store, ConfigId.B4)
    debate_calls = [c for c in llm.calls_for(AgentRole.RESEARCH) if "Debate round" in c.text()]
    assert debate_calls and all("not such a reason" in c.text() for c in debate_calls)


async def test_guard_sends_an_override_back_and_accepts_the_consensus(store):
    # Both investigators conclude refuted (default fakes); the Adjudicator first says supported.
    res, llm = await run(store, ConfigId.B4, **{AgentRole.ADJUDICATOR: iter([adjudicator("supported"), adjudicator("refuted")])})
    calls = llm.calls_for(AgentRole.ADJUDICATOR)
    assert len(calls) == 2 and "Both investigators ended the debate at refuted" in calls[1].text()
    assert res.verdict.label == "refuted"
    assert not any(OVERRULED in q for q in res.verdict.qualifications)


async def test_guard_keeps_an_insisted_override_but_says_so(store):
    res, llm = await run(store, ConfigId.B4, **{AgentRole.ADJUDICATOR: iter([adjudicator("supported")] * 2)})
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 2
    assert res.verdict.label == "supported"
    assert any(OVERRULED in q and "refuted" in q for q in res.verdict.qualifications)


async def test_no_guard_in_b3(store):
    res, llm = await run(store, ConfigId.B3, **{AgentRole.ADJUDICATOR: iter([adjudicator("supported")])})
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 1 and res.verdict.label == "supported"


async def test_no_guard_when_the_investigators_disagree(store):
    res, llm = await run(store, ConfigId.B4, **{
        AgentRole.SKEPTIC: agent(investigator("great wall myth orbit", "supports", "supported"), debater(["none"])),
        AgentRole.ADJUDICATOR: iter([adjudicator("conflicting_evidence")]),
    })
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 1
    assert res.verdict.label == "conflicting_evidence"


# --- B5: self-consistent adjudication -----------------------------------------

def test_b5_is_b4_plus_three_adjudication_votes():
    b4, b5 = RunConfig(config_id=ConfigId.B4), RunConfig(config_id=ConfigId.B5)
    assert (b5.debate, b5.source_evaluator, b5.consensus_guard) == (b4.debate, b4.source_evaluator, b4.consensus_guard)
    assert (b4.adjudication_votes, b5.adjudication_votes) == (1, 3)
    assert PROMPT_VERSIONS[ConfigId.B5] == PROMPT_VERSIONS[ConfigId.B4]


async def test_b5_majority_of_votes_wins(store):
    # First verdict refuted (the investigators' consensus), then two independent votes for conflicting.
    script = [adjudicator("refuted"), adjudicator("conflicting_evidence"), adjudicator("conflicting_evidence")]
    res, llm = await run(store, ConfigId.B5, **{AgentRole.ADJUDICATOR: iter(script)})
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 3
    assert res.verdict.label == "conflicting_evidence"
    assert any("Adjudicator votes (3): refuted, conflicting_evidence, conflicting_evidence" in q for q in res.verdict.qualifications)
    assert any(OVERRULED in q for q in res.verdict.qualifications)  # the vote overruled a unanimous debate: say so


async def test_b5_keeps_the_first_verdict_without_a_majority(store):
    script = [adjudicator("refuted"), adjudicator("supported"), adjudicator("conflicting_evidence")]
    res, _ = await run(store, ConfigId.B5, **{AgentRole.ADJUDICATOR: iter(script)})
    assert res.verdict.label == "refuted"


async def test_b5_vote_with_invalid_citations_abstains(store):
    script = [adjudicator("refuted"), adjudicator("supported", extra_citations=("ev_999",)), adjudicator("refuted")]
    res, _ = await run(store, ConfigId.B5, **{AgentRole.ADJUDICATOR: iter(script)})
    assert res.verdict.label == "refuted"
    assert any("refuted, " in q and "refuted." in q for q in res.verdict.qualifications)


async def test_b4_adjudicates_once(store):
    _, llm = await run(store, ConfigId.B4)
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 1
