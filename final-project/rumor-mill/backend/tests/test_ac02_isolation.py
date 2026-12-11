"""AC-2 (target: fake): first passes are isolated (FR-3)."""

from __future__ import annotations

from rumor_mill.orchestrator import run_investigation
from rumor_mill.retrieval import FakeDoc, FakeRetrieval
from rumor_mill.schemas import AgentRole, InvestigationStatus, RunConfig
from rumor_mill.store import Store, make_engine
from tests.fakes import agent, debater, default_llm, investigator

R_MARK, S_MARK = "MARKER-RESEARCH-7f3a", "MARKER-SKEPTIC-91c2"


async def test_first_pass_contexts_never_contain_the_other_agents_work():
    corpus = FakeRetrieval({
        "alpha": [FakeDoc("R doc", f"{R_MARK} research finding. More text.", url="https://example.org/r")],
        "beta": [FakeDoc("S doc", f"{S_MARK} skeptic finding. More text.", url="https://example.org/s")],
    })
    llm = default_llm(**{
        AgentRole.RESEARCH: agent(investigator("alpha", "supports", "supported"), debater(["none"])),
        AgentRole.SKEPTIC: agent(investigator("beta", "refutes", "refuted"), debater(["none"])),
    })
    store = Store(make_engine("sqlite://"))
    res = await run_investigation("claim", RunConfig(), corpus, llm, store)
    assert res.status in (InvestigationStatus.COMPLETED, InvestigationStatus.INCONCLUSIVE)

    def first_pass(agent_role):
        return [c for c in llm.calls_for(agent_role) if "Debate round" not in c.text()]

    assert first_pass(AgentRole.RESEARCH) and first_pass(AgentRole.SKEPTIC)
    for call in first_pass(AgentRole.RESEARCH):
        assert S_MARK not in call.text()
    for call in first_pass(AgentRole.SKEPTIC):
        assert R_MARK not in call.text()
    # Sanity: each agent did see its own marker, and debate shares both.
    assert any(R_MARK in c.text() for c in first_pass(AgentRole.RESEARCH))
    debate_calls = [c for c in llm.calls if "Debate round" in c.text()]
    assert debate_calls and all(R_MARK in c.text() and S_MARK in c.text() for c in debate_calls)
