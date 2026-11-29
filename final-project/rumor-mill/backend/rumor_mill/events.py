"""Event contract: the single source of truth for the timeline, graph, and replay.

This is a shared contract with the frontend (Jenna mirrors it in TypeScript)
and with the benchmark harness. Tell the group before changing it.

Every event has the same envelope. `payload` is validated against the model
registered for its `event_type` in PAYLOADS before it is stored, and events
are persisted before they are streamed (NFR-4).

Graph mapping (FR-22), for the frontend:

  investigation_started  -> Claim node
  document_retrieved     -> Source node; RETRIEVED edge agent -> source
  evidence_added         -> Evidence node; CONTAINS edge source -> evidence;
                            SUPPORTS / REFUTES edge evidence -> claim (by stance)
  hard_check_result      -> mark evidence eligible or excluded (keep it visible)
  evidence_rated         -> ratings + warnings on the evidence node
  position_stated        -> Assessment node for that agent; STATES edge agent -> assessment;
                            CITES edges to evidence
  debate_message         -> CHALLENGES edge sender -> each evidence_id
                            (when requested_action is challenge)
  position_revised       -> new Assessment node; REVISES edge new -> previous
  verdict_issued         -> Assessment node "verdict"; STATES edge from the adjudicator; CITES edges
  citation_rejected      -> mark that citation as rejected in the report

STATES is not in FR-22's edge list; it links an agent to its own assessments
so they don't float unattached. rumor_mill/graph.py is the reference builder
(GET /api/investigations/{id}/graph returns its output).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .schemas import (
    AgentRole,
    DebateMessage,
    Evidence,
    EvidenceRatings,
    HardCheckResult,
    InvestigationStatus,
    Position,
    RecheckRequest,
    RunConfig,
    Source,
    Stage,
    Usage,
    Verdict,
)


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EventType(StrEnum):
    INVESTIGATION_STARTED = "investigation_started"
    STAGE_STARTED = "stage_started"
    STAGE_FINISHED = "stage_finished"
    SEARCH_ISSUED = "search_issued"
    DOCUMENT_RETRIEVED = "document_retrieved"
    EVIDENCE_ADDED = "evidence_added"
    HARD_CHECK_RESULT = "hard_check_result"
    EVIDENCE_RATED = "evidence_rated"
    POSITION_STATED = "position_stated"
    DEBATE_MESSAGE = "debate_message"
    POSITION_REVISED = "position_revised"
    RECHECK_REQUESTED = "recheck_requested"
    LIMIT_REACHED = "limit_reached"
    VERDICT_ISSUED = "verdict_issued"
    CITATION_REJECTED = "citation_rejected"
    AGENT_FAILED = "agent_failed"
    STATUS_CHANGED = "status_changed"


# ---------------------------------------------------------------------------
# Payloads, one per event type
# ---------------------------------------------------------------------------


class InvestigationStarted(_Payload):
    claim: str
    config: RunConfig
    original_url: str | None = None


class StageStarted(_Payload):
    stage: Stage
    round: int | None = None  # debate round, 1-based


class StageFinished(_Payload):
    stage: Stage
    round: int | None = None
    # e.g. "completed", "no_new_challenges", "limit_reached", "skipped_by_config",
    # "agent_failed". Every skipped stage records why (AC-1).
    reason: str


class SearchHit(_Payload):
    result_id: str  # what the agent passes to an open step
    title: str | None = None
    url: str | None = None
    benchmark_doc_id: str | None = None
    snippet: str | None = None  # display only; never usable as evidence (FR-5)


class SearchIssued(_Payload):
    stage: Stage
    query: str
    hits: list[SearchHit]


class DocumentRetrieved(_Payload):
    stage: Stage
    result_id: str
    source: Source


class EvidenceAdded(_Payload):
    evidence: Evidence  # hard_checks and ratings are None at this point


class HardCheckResultPayload(_Payload):
    evidence_id: str
    result: HardCheckResult
    eligible: bool
    exclusion_reason: str | None = None


class EvidenceRated(_Payload):
    evidence_id: str
    ratings: EvidenceRatings


class PositionStated(_Payload):
    stage: Stage
    position: Position
    open_questions: list[str] = Field(default_factory=list)


class DebateMessagePayload(_Payload):
    round: int
    message_id: str  # assigned by code, e.g. "msg_2"
    message: DebateMessage


class PositionRevised(_Payload):
    round: int | None = None  # None when not during debate
    previous: Position
    revised: Position


class RecheckRequested(_Payload):
    request: RecheckRequest


class LimitReached(_Payload):
    stage: Stage
    limit: str  # a field name of schemas.Limits, e.g. "first_pass_searches"
    value: int | float


class VerdictIssued(_Payload):
    verdict: Verdict  # already validated: every citation resolves (NFR-2)


class CitationRejected(_Payload):
    evidence_id: str
    reason: str  # e.g. "unknown_evidence_id", "quote_not_found", "source_unavailable"


class AgentFailed(_Payload):
    stage: Stage
    error: str
    will_continue: bool  # False means the run ends


class StatusChanged(_Payload):
    status: InvestigationStatus
    reason: str | None = None
    usage: Usage | None = None  # totals, set on the final status change


PAYLOADS: dict[EventType, type[_Payload]] = {
    EventType.INVESTIGATION_STARTED: InvestigationStarted,
    EventType.STAGE_STARTED: StageStarted,
    EventType.STAGE_FINISHED: StageFinished,
    EventType.SEARCH_ISSUED: SearchIssued,
    EventType.DOCUMENT_RETRIEVED: DocumentRetrieved,
    EventType.EVIDENCE_ADDED: EvidenceAdded,
    EventType.HARD_CHECK_RESULT: HardCheckResultPayload,
    EventType.EVIDENCE_RATED: EvidenceRated,
    EventType.POSITION_STATED: PositionStated,
    EventType.DEBATE_MESSAGE: DebateMessagePayload,
    EventType.POSITION_REVISED: PositionRevised,
    EventType.RECHECK_REQUESTED: RecheckRequested,
    EventType.LIMIT_REACHED: LimitReached,
    EventType.VERDICT_ISSUED: VerdictIssued,
    EventType.CITATION_REJECTED: CitationRejected,
    EventType.AGENT_FAILED: AgentFailed,
    EventType.STATUS_CHANGED: StatusChanged,
}

assert set(PAYLOADS) == set(EventType), "every EventType needs a payload model"


# ---------------------------------------------------------------------------
# Envelope
# ---------------------------------------------------------------------------


class Event(BaseModel):
    """The envelope every event uses, stored and streamed as-is."""

    model_config = ConfigDict(extra="forbid")

    sequence: int  # 1-based, per investigation, assigned by the event writer
    investigation_id: str
    event_type: EventType
    agent_id: AgentRole
    timestamp: datetime
    payload: dict[str, Any]

    def typed_payload(self) -> _Payload:
        return PAYLOADS[self.event_type].model_validate(self.payload)


def validate_payload(event_type: EventType, payload: _Payload | dict[str, Any]) -> dict[str, Any]:
    """Validate a payload for its event type and return it as JSON-ready data."""
    model = PAYLOADS[event_type]
    if isinstance(payload, BaseModel):
        if not isinstance(payload, model):
            raise TypeError(f"{event_type} expects {model.__name__}, got {type(payload).__name__}")
        return payload.model_dump(mode="json")
    return model.model_validate(payload).model_dump(mode="json")
