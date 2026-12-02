"""Shared data contracts for Rumor Mill.

This is a shared contract: the orchestrator, retrieval, checks, benchmark
harness, and (via events.py) the frontend all depend on it. Tell the group
before changing a field.

Two kinds of models live here:

- Records the orchestrator stores and shows (Source, Evidence, ...). Only
  orchestrator code creates these, after validation. IDs are assigned by code.
- Agent outputs (AgentStep, EvaluationOutput, DebateMessage,
  AdjudicatorOutput). These are what a model returns. They refer to
  sources and evidence by ID and never assign IDs themselves.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class AgentRole(StrEnum):
    RESEARCH = "research"
    SKEPTIC = "skeptic"
    SOURCE_EVALUATOR = "source_evaluator"
    ADJUDICATOR = "adjudicator"
    SINGLE = "single"  # B0 baseline agent
    ORCHESTRATOR = "orchestrator"  # code, not a model
    CLAIM_EXTRACTOR = "claim_extractor"  # FR-2: pulls one claim from a URL; never in events


class VerdictLabel(StrEnum):
    SUPPORTED = "supported"
    REFUTED = "refuted"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class InvestigationStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INCONCLUSIVE = "inconclusive"


TERMINAL_STATUSES = frozenset(
    {
        InvestigationStatus.COMPLETED,
        InvestigationStatus.FAILED,
        InvestigationStatus.CANCELLED,
        InvestigationStatus.INCONCLUSIVE,
    }
)


class Stance(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    CONTEXT = "context"  # relevant but neither supports nor refutes


class Rating(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class Stage(StrEnum):
    FIRST_PASS = "first_pass"
    EVALUATION = "evaluation"
    DEBATE = "debate"
    ADJUDICATION = "adjudication"
    RECHECK = "recheck"
    FINISH = "finish"


class ConfigId(StrEnum):
    B0 = "B0"  # single agent + citation validation
    B1 = "B1"  # research + skeptic + adjudicator
    B2 = "B2"  # B1 + debate
    B3 = "B3"  # B2 + source evaluator (full Rumor Mill; the app uses this)
    # Improvement round (Dec 2026), from the held-out analysis; tuned on dev only:
    B4 = "B4"  # B3 + v3 prompts (question-driven Research, diversified Skeptic) + consensus guard
    B5 = "B5"  # B4 + self-consistent adjudication: 3 independent verdicts, majority wins


# ---------------------------------------------------------------------------
# Run configuration and limits
# ---------------------------------------------------------------------------


class Limits(_Model):
    """Per-investigation limits. All are enforced by orchestrator code."""

    first_pass_searches: int = 6  # per agent
    first_pass_documents: int = 8  # per agent
    debate_rounds: int = 2
    debate_followup_searches: int = 2  # per agent per round
    rechecks: int = 1
    recheck_searches: int = 2
    wall_clock_seconds: int = 300
    retrieval_cutoff_seconds: int = 240  # no new retrieval after this
    # Smoke test (Nov 29, 50 runs): largest run 200,446 tokens (AVeriTeC B0),
    # B3 median 65k (FEVER) and 128k (AVeriTeC). 1.5x the largest bounds a
    # runaway run (~$0.07 at gpt-5.6-luna prices) without cutting normal ones.
    token_cap: int | None = 300_000
    adjudication_reserve_fraction: float = 0.20


class RunConfig(_Model):
    config_id: ConfigId = ConfigId.B3
    model: str = "gpt-5.6-luna"
    limits: Limits = Field(default_factory=Limits)
    prompt_version: str = "v0"
    seed: int | None = None

    @property
    def multi_agent(self) -> bool:
        return self.config_id != ConfigId.B0

    @property
    def debate(self) -> bool:
        return self.config_id in (ConfigId.B2, ConfigId.B3, ConfigId.B4, ConfigId.B5)

    @property
    def source_evaluator(self) -> bool:
        return self.config_id in (ConfigId.B3, ConfigId.B4, ConfigId.B5)

    @property
    def consensus_guard(self) -> bool:
        """The Adjudicator must justify overruling a unanimous debate (B4)."""
        return self.config_id in (ConfigId.B4, ConfigId.B5)

    @property
    def adjudication_votes(self) -> int:
        """Independent Adjudicator verdicts per run; the majority label wins (B5)."""
        return 3 if self.config_id == ConfigId.B5 else 1


# ---------------------------------------------------------------------------
# Stored records (created by orchestrator code only)
# ---------------------------------------------------------------------------


class PassageLocation(_Model):
    """Where a quote sits in its document.

    FEVER passages set page_id + sentence_id. Web passages set char offsets.
    """

    page_id: str | None = None
    sentence_id: int | None = None
    char_start: int | None = None
    char_end: int | None = None


class Source(_Model):
    id: str  # assigned by code, e.g. "src_3"
    url: str | None = None  # web runs
    benchmark_doc_id: str | None = None  # benchmark runs
    canonical_url: str | None = None
    title: str | None = None
    published_at: datetime | None = None
    retrieved_at: datetime
    available: bool = True
    content_hash: str  # sha256 of the stored document text


class HardCheckResult(_Model):
    """Exact checks done by code (Ceyda's checks/ package)."""

    quote_found: bool
    source_available: bool
    duplicate_of: str | None = None  # evidence ID this duplicates, if any
    published_at_known: bool
    passed: bool  # False means the evidence cannot be cited
    reason: str | None = None  # set when passed is False


class EvidenceRatings(_Model):
    """Judgment fields come from the Source Evaluator; derived fields from code."""

    relevance: Rating = Rating.UNKNOWN
    directness: Rating = Rating.UNKNOWN
    independence: Rating = Rating.UNKNOWN
    provenance: Rating = Rating.UNKNOWN
    warnings: list[str] = Field(default_factory=list)
    # Derived by code:
    corroboration_count: int | None = None
    recency_days: int | None = None  # claim date minus publication date, when both known


class Evidence(_Model):
    id: str  # assigned by code, e.g. "ev_7"
    source_id: str
    quote: str  # exact passage text from the retrieved document
    location: PassageLocation
    stance: Stance
    retrieved_by: AgentRole
    stage: Stage
    note: str | None = None  # the agent's short reason for extracting it
    hard_checks: HardCheckResult | None = None
    ratings: EvidenceRatings | None = None  # None means unrated: show a warning
    eligible: bool = False  # True only if hard checks passed
    exclusion_reason: str | None = None


# ---------------------------------------------------------------------------
# Agent outputs (what a model returns; validated by code before use)
# ---------------------------------------------------------------------------


class Position(_Model):
    label: VerdictLabel
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceCandidate(_Model):
    """A quote an agent wants to record. Code assigns the evidence ID."""

    source_id: str  # must be a document this agent opened
    quote: str
    location: PassageLocation = Field(default_factory=PassageLocation)
    stance: Stance
    note: str | None = None


class FirstPassResult(_Model):
    evidence: list[EvidenceCandidate]
    position: Position
    open_questions: list[str] = Field(default_factory=list)


# Research, Skeptic, and Single agents act one step at a time. Each model call
# returns exactly one step; code runs it, enforces limits, and feeds back the
# result. This keeps every call a single validated response.


class SearchStep(_Model):
    action: Literal["search"] = "search"
    query: str


class OpenStep(_Model):
    action: Literal["open"] = "open"
    result_id: str  # an ID from an earlier search result


class FinishStep(_Model):
    action: Literal["finish"] = "finish"
    result: FirstPassResult


AgentStep = Annotated[SearchStep | OpenStep | FinishStep, Field(discriminator="action")]


class AgentStepOutput(_Model):
    """Wrapper so AgentStep can be requested as a single response model."""

    step: AgentStep


class EvidenceRatingOutput(_Model):
    evidence_id: str
    relevance: Rating
    directness: Rating
    independence: Rating
    provenance: Rating
    warnings: list[str] = Field(default_factory=list)


class EvaluationOutput(_Model):
    ratings: list[EvidenceRatingOutput]


class RequestedAction(StrEnum):
    NONE = "none"
    CHALLENGE = "challenge"  # dispute the target's evidence or reasoning
    FOLLOW_UP_SEARCH = "follow_up_search"
    CONCEDE = "concede"


class DebateMessage(_Model):
    sender: AgentRole
    target: AgentRole
    evidence_ids: list[str]  # existing evidence this message is about
    argument: str
    requested_action: RequestedAction
    follow_up_queries: list[str] = Field(default_factory=list)  # code caps these
    position_revision: Position | None = None  # None means position unchanged


class Verdict(_Model):
    label: VerdictLabel
    citations: list[str]  # evidence IDs; code validates every one
    qualifications: list[str] = Field(default_factory=list)
    uncertainty: str  # prose; never a probability (FR-10)
    unresolved_disagreements: list[str] = Field(default_factory=list)


class RecheckRequest(_Model):
    queries: list[str]  # code runs at most Limits.recheck_searches
    reason: str


class VerdictDecision(_Model):
    decision: Literal["verdict"] = "verdict"
    verdict: Verdict


class RecheckDecision(_Model):
    decision: Literal["recheck"] = "recheck"
    recheck: RecheckRequest


class AdjudicatorOutput(_Model):
    output: Annotated[VerdictDecision | RecheckDecision, Field(discriminator="decision")]


class ClaimExtraction(_Model):
    """FR-2: one candidate claim from an article, for the user to confirm."""

    claim: str | None  # None if the page has no checkable factual claim
    quote: str | None = None  # the sentence the claim came from
    reason: str


# ---------------------------------------------------------------------------
# Usage
# ---------------------------------------------------------------------------


class Usage(_Model):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    searches: int = 0
    documents: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cost_usd=self.cost_usd + other.cost_usd,
            searches=self.searches + other.searches,
            documents=self.documents + other.documents,
        )
