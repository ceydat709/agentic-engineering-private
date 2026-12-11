"""Curated, offline demonstration runs. Unknown claims never receive an evidence-backed verdict."""

from contextvars import ContextVar
from dataclasses import dataclass
import re

from rumor_mill.devfakes import adjudicator, agent, default_llm, investigator
from rumor_mill.llm.fake import always
from rumor_mill.retrieval import FakeDoc, FakeRetrieval
from rumor_mill.schemas import AgentRole


@dataclass(frozen=True)
class Scenario:
    label: str
    docs: tuple[FakeDoc, FakeDoc]
    reasons: tuple[str, str]
    conclusion: str


def key(claim: str) -> str:
    return " ".join(re.findall(r"\w+", claim.casefold()))


SCENARIOS = {
    key("The Great Wall of China is visible from space with the naked eye."): Scenario(
        "refuted",
        (
            FakeDoc("Sample · Astronaut account", "Astronauts could not see the Great Wall with the naked eye."),
            FakeDoc("Sample · Orbital photography note", "A photograph made with a long lens does not establish naked-eye visibility."),
        ),
        ("The sample astronaut account directly addresses unaided visibility.", "The sample photograph does not meet the claim’s naked-eye condition."),
        "The sample astronaut account contradicts unaided visibility, and the long-lens photograph does not support it.",
    ),
    key("Octopuses have three hearts."): Scenario(
        "supported",
        (
            FakeDoc("Sample · Octopus anatomy", "An octopus has two hearts that pump blood to the gills and one that pumps blood to the body."),
            FakeDoc("Sample · Circulatory system note", "Octopus circulation uses one systemic heart and two branchial hearts."),
        ),
        ("The sample anatomy note accounts for three hearts by function.", "The sample circulation note independently describes one systemic and two branchial hearts."),
        "Both sample passages describe one systemic heart and two branchial hearts, for a total of three.",
    ),
    key("The Sun is a planet."): Scenario(
        "refuted",
        (
            FakeDoc("Sample · Solar classification", "The Sun is the star at the center of the solar system."),
            FakeDoc("Sample · Stars and planets", "A star produces energy by nuclear fusion, and the Sun is such a star."),
        ),
        ("The sample classification explicitly identifies the Sun as a star.", "The sample definition gives a physical reason for classifying the Sun as a star."),
        "The sample evidence classifies the Sun as a star and identifies a defining characteristic of that category.",
    ),
}

demo_claim: ContextVar[str] = ContextVar("demo_claim", default="")


def make_retrieval():
    scenario = SCENARIOS.get(key(demo_claim.get()))
    return FakeRetrieval({
        "sample primary": [scenario.docs[0]],
        "sample independent": [scenario.docs[1]],
    } if scenario else {})


def make_llm():
    claim = demo_claim.get()
    scenario = SCENARIOS.get(key(claim))
    label = scenario.label if scenario else "insufficient_evidence"
    stance = {"supported": "supports", "refuted": "refutes"}.get(label, "context")

    def investigation(query, reason):
        step = investigator(query, stance, label)

        def explain(request):
            result = step(request)
            if result["step"]["action"] == "finish":
                result["step"]["result"]["position"]["rationale"] = reason
            return result

        return agent(explain)

    def finish(request):
        result = adjudicator(label)(request)
        verdict = result["output"]["verdict"]
        verdict["qualifications"] = [
            scenario.conclusion if scenario else "The bundled examples contain no evidence about this claim."
        ]
        verdict["uncertainty"] = "This run uses scripted agents and a curated offline corpus. It does not perform a web search."
        return result

    reasons = scenario.reasons if scenario else (
        "No relevant sources were found in the curated demo corpus.",
        "There is no relevant passage to corroborate or challenge.",
    )
    queries = ("sample primary", "sample independent") if scenario else (
        "sample lookup: " + claim[:280], "sample counterevidence lookup: " + claim[:280],
    )
    return default_llm(
        delay=0.65,
        **{
            AgentRole.RESEARCH: investigation(queries[0], reasons[0]),
            AgentRole.SKEPTIC: investigation(queries[1], reasons[1]),
            AgentRole.ADJUDICATOR: always(finish),
        },
    )
