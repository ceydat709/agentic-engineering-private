"""Generate sample_run.jsonl: one hand-scripted B3 investigation.

The events go through the real Store, so every payload is validated and
sequence numbers are assigned exactly as in a live run. Timestamps are then
fixed to a deterministic clock so the file doesn't change on regeneration.

Run from backend/:  python -m tests.fixtures.make_sample_run

The scenario touches every event type, so the frontend can build every node,
edge, and run state from it. Sources are made up and marked as fixtures.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rumor_mill.events import (
    AgentFailed,
    CitationRejected,
    DebateMessagePayload,
    DocumentRetrieved,
    EventType,
    EvidenceAdded,
    EvidenceRated,
    HardCheckResultPayload,
    InvestigationStarted,
    LimitReached,
    PositionRevised,
    PositionStated,
    RecheckRequested,
    SearchHit,
    SearchIssued,
    StageFinished,
    StageStarted,
    VerdictIssued,
)
from rumor_mill.schemas import (
    AgentRole,
    DebateMessage,
    Evidence,
    EvidenceRatings,
    HardCheckResult,
    InvestigationStatus,
    PassageLocation,
    Position,
    Rating,
    RecheckRequest,
    RequestedAction,
    RunConfig,
    Source,
    Stage,
    Stance,
    Usage,
    Verdict,
    VerdictLabel,
)
from rumor_mill.store import Store, make_engine

OUT = Path(__file__).with_name("sample_run.jsonl")
GRAPH_OUT = Path(__file__).with_name("sample_graph.json")  # backend graph for the frontend parity test
INV = "inv_fixture_001"
CLAIM = "The Great Wall of China is visible from space with the naked eye."
T0 = datetime(2026, 12, 1, 15, 0, 0, tzinfo=UTC)

R, S, E, A, O = (
    AgentRole.RESEARCH,
    AgentRole.SKEPTIC,
    AgentRole.SOURCE_EVALUATOR,
    AgentRole.ADJUDICATOR,
    AgentRole.ORCHESTRATOR,
)


def build() -> list[dict]:
    store = Store(make_engine("sqlite://"))
    config = RunConfig()
    store.create_investigation(INV, CLAIM, config)
    ev = lambda t, a, p: store.append(INV, t, a, p)  # noqa: E731

    def source(n: int, title: str, published: str | None) -> Source:
        return Source(
            id=f"src_{n}",
            url=f"https://example.org/fixture/source-{n}",
            canonical_url=f"https://example.org/fixture/source-{n}",
            title=f"{title} (fixture)",
            published_at=datetime.fromisoformat(published) if published else None,
            retrieved_at=T0,
            content_hash=f"{n:064x}",
        )

    def evidence(n: int, src: int, quote: str, stance: Stance, by: AgentRole, stage: Stage, start: int):
        return Evidence(
            id=f"ev_{n}",
            source_id=f"src_{src}",
            quote=quote,
            location=PassageLocation(char_start=start, char_end=start + len(quote)),
            stance=stance,
            retrieved_by=by,
            stage=stage,
        )

    passed = HardCheckResult(quote_found=True, source_available=True, published_at_known=True, passed=True)

    ev(EventType.INVESTIGATION_STARTED, O, InvestigationStarted(claim=CLAIM, config=config))
    ev(EventType.STATUS_CHANGED, O, {"status": InvestigationStatus.RUNNING})

    # --- First pass: Research and Skeptic in parallel, isolated --------------
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.FIRST_PASS))

    ev(EventType.SEARCH_ISSUED, R, SearchIssued(
        stage=Stage.FIRST_PASS, query="Great Wall of China visible from space",
        hits=[
            SearchHit(result_id="r1", title="Astronaut accounts of the Great Wall", url="https://example.org/fixture/source-1", snippet="Astronauts report the wall is hard to see..."),
            SearchHit(result_id="r2", title="Travel trivia: world wonders", url="https://example.org/fixture/source-2", snippet="The only man-made structure visible from space..."),
        ]))
    ev(EventType.SEARCH_ISSUED, S, SearchIssued(
        stage=Stage.FIRST_PASS, query="Great Wall naked eye low Earth orbit myth",
        hits=[
            SearchHit(result_id="s1", title="Space agency: the Great Wall from orbit", url="https://example.org/fixture/source-3", snippet="Not visible to the naked eye..."),
            SearchHit(result_id="s2", title="Travel trivia: world wonders (mirror)", url="https://example.org/fixture/source-4", snippet="The only man-made structure visible from space..."),
        ]))

    src1 = source(1, "Astronaut accounts of the Great Wall", "2019-05-02T00:00:00+00:00")
    src2 = source(2, "Travel trivia: world wonders", None)
    src3 = source(3, "Space agency: the Great Wall from orbit", "2021-03-15T00:00:00+00:00")
    src4 = source(4, "Travel trivia: world wonders (mirror)", None)
    ev(EventType.DOCUMENT_RETRIEVED, R, DocumentRetrieved(stage=Stage.FIRST_PASS, result_id="r1", source=src1))
    ev(EventType.DOCUMENT_RETRIEVED, S, DocumentRetrieved(stage=Stage.FIRST_PASS, result_id="s1", source=src3))
    ev(EventType.DOCUMENT_RETRIEVED, R, DocumentRetrieved(stage=Stage.FIRST_PASS, result_id="r2", source=src2))
    ev(EventType.DOCUMENT_RETRIEVED, S, DocumentRetrieved(stage=Stage.FIRST_PASS, result_id="s2", source=src4))

    e1 = evidence(1, 1, "Several astronauts have said they could not pick out the wall with the naked eye from low Earth orbit.", Stance.REFUTES, R, Stage.FIRST_PASS, 120)
    e2 = evidence(2, 2, "The Great Wall is the only man-made structure visible from space.", Stance.SUPPORTS, R, Stage.FIRST_PASS, 40)
    e3 = evidence(3, 3, "The wall is generally not visible to the unaided eye from orbit, because it is narrow and close in color to its surroundings.", Stance.REFUTES, S, Stage.FIRST_PASS, 310)
    e4 = evidence(4, 4, "The Great Wall is the only man-made structure visible from space.", Stance.SUPPORTS, S, Stage.FIRST_PASS, 40)
    e5 = evidence(5, 3, "Astronauts photographed the wall easily using a 180mm lens.", Stance.CONTEXT, S, Stage.FIRST_PASS, 900)
    for e in (e1, e3, e2, e4, e5):
        ev(EventType.EVIDENCE_ADDED, e.retrieved_by, EvidenceAdded(evidence=e))

    ev(EventType.POSITION_STATED, R, PositionStated(
        stage=Stage.FIRST_PASS,
        position=Position(label=VerdictLabel.CONFLICTING_EVIDENCE, rationale="Popular sources say yes; astronaut accounts say no.", evidence_ids=["ev_1", "ev_2"]),
        open_questions=["Is the 'only structure visible' line traceable to a primary source?"]))
    ev(EventType.POSITION_STATED, S, PositionStated(
        stage=Stage.FIRST_PASS,
        position=Position(label=VerdictLabel.REFUTED, rationale="The space agency source directly says it is not visible unaided.", evidence_ids=["ev_3"]),
        open_questions=[]))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.FIRST_PASS, reason="completed"))

    # --- Evaluation: hard checks (code), then Source Evaluator (model) -------
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.EVALUATION))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(evidence_id="ev_1", result=passed, eligible=True))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(
        evidence_id="ev_2", result=HardCheckResult(quote_found=True, source_available=True, published_at_known=False, passed=True), eligible=True))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(evidence_id="ev_3", result=passed, eligible=True))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(
        evidence_id="ev_4",
        result=HardCheckResult(quote_found=True, source_available=True, duplicate_of="ev_2", published_at_known=False, passed=True),
        eligible=True))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(
        evidence_id="ev_5",
        result=HardCheckResult(quote_found=False, source_available=True, published_at_known=True, passed=False, reason="quote_not_found"),
        eligible=False, exclusion_reason="Quote does not appear in the retrieved document."))

    ev(EventType.EVIDENCE_RATED, E, EvidenceRated(evidence_id="ev_1", ratings=EvidenceRatings(
        relevance=Rating.HIGH, directness=Rating.MEDIUM, independence=Rating.HIGH, provenance=Rating.MEDIUM, corroboration_count=2, recency_days=None)))
    ev(EventType.EVIDENCE_RATED, E, EvidenceRated(evidence_id="ev_2", ratings=EvidenceRatings(
        relevance=Rating.HIGH, directness=Rating.LOW, independence=Rating.LOW, provenance=Rating.LOW,
        warnings=["No author or date; repeats a common myth without a source."], corroboration_count=1)))
    ev(EventType.EVIDENCE_RATED, E, EvidenceRated(evidence_id="ev_3", ratings=EvidenceRatings(
        relevance=Rating.HIGH, directness=Rating.HIGH, independence=Rating.HIGH, provenance=Rating.HIGH, corroboration_count=2)))
    ev(EventType.EVIDENCE_RATED, E, EvidenceRated(evidence_id="ev_4", ratings=EvidenceRatings(
        relevance=Rating.HIGH, directness=Rating.LOW, independence=Rating.LOW, provenance=Rating.LOW,
        warnings=["Duplicate of ev_2 (mirror site); does not count as independent corroboration."], corroboration_count=1)))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.EVALUATION, reason="completed"))

    # --- Debate round 1 --------------------------------------------------------
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.DEBATE, round=1))
    ev(EventType.DEBATE_MESSAGE, S, DebateMessagePayload(round=1, message_id="msg_1", message=DebateMessage(
        sender=S, target=R, evidence_ids=["ev_2", "ev_4"],
        argument="ev_2 and ev_4 are the same unsourced sentence on two sites. They are one weak source, not two.",
        requested_action=RequestedAction.CHALLENGE)))
    ev(EventType.DEBATE_MESSAGE, R, DebateMessagePayload(round=1, message_id="msg_2", message=DebateMessage(
        sender=R, target=S, evidence_ids=["ev_3"],
        argument="ev_3 is strong, but I want a second independent account before dropping the conflict.",
        requested_action=RequestedAction.FOLLOW_UP_SEARCH,
        follow_up_queries=["astronaut Great Wall naked eye ISS", "Great Wall visible orbit photograph", "Great Wall seen from Moon"])))
    ev(EventType.LIMIT_REACHED, O, LimitReached(stage=Stage.DEBATE, limit="debate_followup_searches", value=2))
    ev(EventType.SEARCH_ISSUED, R, SearchIssued(stage=Stage.DEBATE, query="astronaut Great Wall naked eye ISS", hits=[
        SearchHit(result_id="r3", title="Interview: what the wall looks like from the station", url="https://example.org/fixture/source-5", snippet="I looked for it and couldn't find it...")]))
    src5 = source(5, "Interview: what the wall looks like from the station", "2023-08-09T00:00:00+00:00")
    ev(EventType.DOCUMENT_RETRIEVED, R, DocumentRetrieved(stage=Stage.DEBATE, result_id="r3", source=src5))
    e6 = evidence(6, 5, "I looked for the Great Wall many times and never could see it without a camera lens.", Stance.REFUTES, R, Stage.DEBATE, 512)
    ev(EventType.EVIDENCE_ADDED, R, EvidenceAdded(evidence=e6))
    ev(EventType.HARD_CHECK_RESULT, O, HardCheckResultPayload(evidence_id="ev_6", result=passed, eligible=True))
    ev(EventType.EVIDENCE_RATED, E, EvidenceRated(evidence_id="ev_6", ratings=EvidenceRatings(
        relevance=Rating.HIGH, directness=Rating.HIGH, independence=Rating.HIGH, provenance=Rating.MEDIUM, corroboration_count=3, recency_days=None)))
    ev(EventType.POSITION_REVISED, R, PositionRevised(
        round=1,
        previous=Position(label=VerdictLabel.CONFLICTING_EVIDENCE, rationale="Popular sources say yes; astronaut accounts say no.", evidence_ids=["ev_1", "ev_2"]),
        revised=Position(label=VerdictLabel.REFUTED, rationale="Three independent accounts say it is not visible unaided; the supporting text is one unsourced line.", evidence_ids=["ev_1", "ev_3", "ev_6"])))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.DEBATE, round=1, reason="completed"))

    # --- Debate round 2: Skeptic's output invalid twice; no new challenges ----
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.DEBATE, round=2))
    ev(EventType.AGENT_FAILED, S, AgentFailed(stage=Stage.DEBATE, error="invalid debate message after one repair attempt; dropped", will_continue=True))
    ev(EventType.DEBATE_MESSAGE, R, DebateMessagePayload(round=2, message_id="msg_3", message=DebateMessage(
        sender=R, target=S, evidence_ids=["ev_6"], argument="I agree with your round-1 point; no further challenges.",
        requested_action=RequestedAction.CONCEDE)))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.DEBATE, round=2, reason="no_new_challenges"))

    # --- Adjudication: one recheck, then a verdict ---------------------------
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.ADJUDICATION))
    ev(EventType.RECHECK_REQUESTED, A, RecheckRequested(request=RecheckRequest(
        queries=["origin of claim Great Wall only man-made structure visible from space"],
        reason="Check whether the supporting line has any primary source.")))
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.RECHECK))
    ev(EventType.SEARCH_ISSUED, O, SearchIssued(stage=Stage.RECHECK, query="origin of claim Great Wall only man-made structure visible from space", hits=[]))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.RECHECK, reason="completed"))

    verdict = Verdict(
        label=VerdictLabel.REFUTED,
        citations=["ev_3", "ev_1", "ev_6"],
        qualifications=[
            "Visible in photographs taken with long lenses; the claim is about the naked eye.",
            "Supporting evidence (ev_2, ev_4) is one unsourced sentence on two sites.",
        ],
        uncertainty="Based on astronaut accounts and one space-agency page; no direct measurement was retrieved.",
        unresolved_disagreements=[],
    )
    ev(EventType.CITATION_REJECTED, O, CitationRejected(evidence_id="ev_5", reason="quote_not_found"))
    ev(EventType.VERDICT_ISSUED, A, VerdictIssued(verdict=verdict))
    store.save_verdict(INV, verdict)
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.ADJUDICATION, reason="completed"))
    ev(EventType.STAGE_STARTED, O, StageStarted(stage=Stage.FINISH))
    ev(EventType.STAGE_FINISHED, O, StageFinished(stage=Stage.FINISH, reason="completed"))
    store.set_status(INV, InvestigationStatus.COMPLETED, "verdict validated",
                     usage=Usage(input_tokens=48210, output_tokens=6130, cost_usd=0.0, searches=6, documents=5))

    out = []
    for e in store.events(INV):
        d = e.model_dump(mode="json")
        d["timestamp"] = (T0 + timedelta(seconds=1.5 * e.sequence)).isoformat()
        out.append(d)
    return out


def graph_json(events: list[dict]) -> str:
    from rumor_mill.events import Event
    from rumor_mill.graph import build_graph

    return json.dumps(build_graph([Event.model_validate(e) for e in events]), indent=1, sort_keys=True) + "\n"


def main() -> None:
    events = build()
    OUT.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events))
    GRAPH_OUT.write_text(graph_json(events))
    print(f"wrote {len(events)} events to {OUT} and the graph to {GRAPH_OUT}")


if __name__ == "__main__":
    main()
