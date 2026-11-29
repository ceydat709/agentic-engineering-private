"""Reactive fake agents and a small fake corpus: they read what the
orchestrator sent them, like a real model would, so the full pipeline runs
offline. Used by tests and by the API's keyless demo mode
(RUMOR_MILL_LLM=fake, RUMOR_MILL_RETRIEVAL=fake)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from .llm import FakeLLM, LLMRequest
from .llm.fake import always
from .retrieval import FakeDoc, FakeRetrieval
from .schemas import (
    AdjudicatorOutput,
    AgentRole,
    AgentStepOutput,
    DebateMessage,
    EvaluationOutput,
    RequestedAction,
)

RESULT_ID = re.compile(r'"result_id": "([^"]+)"')
DOC = re.compile(r'<retrieved_document source_id="([^"]+)"[^>]*>\n(.*?)\n</retrieved_document>', re.S)
EV_ID = re.compile(r'"evidence_id": "([^"]+)"')


def investigator(query: str, stance: str, label: str, quote: str | None = None) -> Callable[[LLMRequest], dict]:
    """search once -> open the first unopened result -> finish quoting the
    first sentence of each opened doc (or `quote` verbatim)."""

    def act(req: LLMRequest) -> dict:
        text = req.text()
        docs = DOC.findall(text)
        results = RESULT_ID.findall(text)
        opened = {m for m in re.findall(r'"action":"open","result_id":"([^"]+)"', text)}
        must_finish = "must return a finish step" in req.messages[-1].content
        if not must_finish and "<search_results query=" not in text and "Budget left: 0 searches" not in req.messages[-1].content:
            return {"step": {"action": "search", "query": query}}
        unopened = [r for r in results if r not in opened]
        if not must_finish and unopened and not docs:
            return {"step": {"action": "open", "result_id": unopened[0]}}
        evidence = [
            {"source_id": sid, "quote": quote or body.split(". ")[0].strip().rstrip(".") + ".", "stance": stance}
            for sid, body in docs
        ]
        return {"step": {"action": "finish", "result": {
            "evidence": evidence,
            "position": {"label": label, "rationale": f"{label} based on what I read"},
            "open_questions": [],
        }}}

    return act


def debater(actions: list[str]) -> Callable[[LLMRequest], dict]:
    """Return the requested_action for each round in order (last one repeats)."""

    def act(req: LLMRequest) -> dict:
        rnd = int(re.search(r"Debate round (\d+)", req.text()).group(1))
        action = actions[min(rnd, len(actions)) - 1]
        ids = EV_ID.findall(req.text())
        return {
            "sender": "research", "target": "skeptic",  # code overwrites these
            "evidence_ids": ids[:1], "argument": f"round {rnd} argument", "requested_action": action,
            "follow_up_queries": ["follow up query one", "follow up query two", "three", "four"]
            if action == RequestedAction.FOLLOW_UP_SEARCH else [],
        }

    return act


def agent(investigate: Callable[[LLMRequest], dict], debate: Callable[[LLMRequest], dict] | None = None):
    """One role that investigates, and debates when asked to."""
    debate = debate or debater(["none"])
    return always(lambda r: debate(r) if "Debate round" in r.text() and "Debate follow-up" not in r.text() else investigate(r))


def evaluator(req: LLMRequest) -> dict:
    block = req.text().split("Rate these evidence items:")[-1]
    return {"ratings": [
        {"evidence_id": i, "relevance": "high", "directness": "medium", "independence": "high", "provenance": "medium"}
        for i in EV_ID.findall(block)
    ]}


def adjudicator(label: str = "refuted", extra_citations: tuple[str, ...] = ()) -> Callable[[LLMRequest], dict]:
    def act(req: LLMRequest) -> dict:
        eligible = req.text().split("Eligible evidence")[1].split("Excluded evidence")[0]
        return {"output": {"decision": "verdict", "verdict": {
            "label": label, "citations": EV_ID.findall(eligible)[:2] + list(extra_citations),
            "qualifications": [], "uncertainty": "Based on a small fake corpus.",
        }}}

    return act


class SlowFakeLLM(FakeLLM):
    """FakeLLM with a delay per call, so a demo graph builds up visibly."""

    def __init__(self, *args, delay: float = 0.4, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.delay = delay

    async def complete(self, request, response_model):
        import asyncio

        await asyncio.sleep(self.delay)
        return await super().complete(request, response_model)


def default_llm(delay: float = 0.0, **overrides) -> FakeLLM:
    script = {
        AgentRole.RESEARCH: agent(investigator("great wall visible space", "refutes", "refuted"), debater(["challenge", "none"])),
        AgentRole.SKEPTIC: agent(investigator("great wall myth orbit", "refutes", "refuted"), debater(["follow_up_search", "none"])),
        AgentRole.SINGLE: always(investigator("great wall visible space", "refutes", "refuted")),
        AgentRole.SOURCE_EVALUATOR: always(evaluator),
        AgentRole.ADJUDICATOR: always(adjudicator()),
    }
    script.update(overrides)
    return SlowFakeLLM(script, delay=delay) if delay else FakeLLM(script)


def default_corpus(**extra: list[FakeDoc]) -> FakeRetrieval:
    corpus = {
        "visible": [FakeDoc("Astronaut accounts", "Astronauts could not see the wall with the naked eye. It is narrow.", url="https://example.org/a")],
        "myth": [FakeDoc("Space agency page", "The wall is not visible from orbit without a lens. Photos used zoom.", url="https://example.org/b")],
        "follow": [FakeDoc("Interview", "I never saw the wall without a camera. It blends in.", url="https://example.org/c")],
    }
    corpus.update(extra)
    return FakeRetrieval(corpus, default=[FakeDoc("Generic", "Nothing relevant here. Filler text.", url="https://example.org/g")])


def event_types(store, inv_id) -> list[str]:
    return [e.event_type for e in store.events(inv_id)]


def dump(store, inv_id) -> str:  # debugging aid
    return "\n".join(f"{e.sequence} {e.agent_id} {e.event_type} {json.dumps(e.payload)[:120]}" for e in store.events(inv_id))


__all__ = ["AdjudicatorOutput", "AgentStepOutput", "DebateMessage", "EvaluationOutput"]
