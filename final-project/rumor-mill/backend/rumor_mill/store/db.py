"""Store: the orchestrator's single write path, plus reads for the API.

Event appends are serialized per process with a lock, so sequence numbers
are gap-free and ordered. Each event is committed before subscribers are
notified (persist before stream, NFR-4).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from ..redact import redact_value
from ..events import Event, EventType, StatusChanged, _Payload, validate_payload
from ..schemas import (
    TERMINAL_STATUSES,
    AgentRole,
    Evidence,
    InvestigationStatus,
    RunConfig,
    Source,
    Verdict,
)
from .models import Base, EventRow, EvidenceRow, InvestigationRow, SourceRow

Subscriber = Callable[[Event], None]


def _now() -> datetime:
    return datetime.now(UTC)


def create_tables(metadata: MetaData, engine: Engine, attempts: int = 10) -> None:
    """create_all checks then creates, so two processes opening a new database at once can both
    try to create a table and one fails with "already exists" (or "locked"). Retrying is safe:
    the next pass sees the tables the other process made and skips them."""
    for attempt in range(attempts):
        try:
            metadata.create_all(engine)
            return
        except OperationalError as e:
            if attempt == attempts - 1 or not ("already exists" in str(e) or "locked" in str(e)):
                raise
            time.sleep(0.05 * (attempt + 1))


def make_engine(url: str = "sqlite:///rumor_mill.sqlite") -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    create_tables(Base.metadata, engine)
    return engine


class Store:
    def __init__(self, engine: Engine) -> None:
        self._sessions = sessionmaker(engine, expire_on_commit=False)
        self._lock = threading.Lock()
        self._subscribers: list[Subscriber] = []

    # -- subscriptions (for SSE fan-out) ------------------------------------

    def subscribe(self, fn: Subscriber) -> Callable[[], None]:
        self._subscribers.append(fn)
        return lambda: self._subscribers.remove(fn)

    # -- investigations -----------------------------------------------------

    def create_investigation(
        self, investigation_id: str, claim: str, config: RunConfig, original_url: str | None = None
    ) -> None:
        now = _now()
        with self._sessions.begin() as s:
            s.add(
                InvestigationRow(
                    id=investigation_id,
                    claim=claim,
                    original_url=original_url,
                    status=InvestigationStatus.RUNNING,
                    config=config.model_dump(mode="json"),
                    created_at=now,
                    updated_at=now,
                )
            )

    def get_investigation(self, investigation_id: str) -> InvestigationRow | None:
        with self._sessions() as s:
            return s.get(InvestigationRow, investigation_id)

    def running_investigation_id(self) -> str | None:
        with self._sessions() as s:
            return s.scalar(
                select(InvestigationRow.id).where(
                    InvestigationRow.status == InvestigationStatus.RUNNING
                )
            )

    def list_investigations(self, limit: int = 50) -> list[InvestigationRow]:
        with self._sessions() as s:
            return list(
                s.scalars(
                    select(InvestigationRow).order_by(InvestigationRow.created_at.desc()).limit(limit)
                )
            )

    # -- events -------------------------------------------------------------

    def append(
        self,
        investigation_id: str,
        event_type: EventType,
        agent_id: AgentRole,
        payload: _Payload | dict[str, Any],
    ) -> Event:
        data = redact_value(validate_payload(event_type, payload))  # no API keys in the event log
        with self._lock:
            with self._sessions.begin() as s:
                last = s.scalar(
                    select(func.max(EventRow.sequence)).where(
                        EventRow.investigation_id == investigation_id
                    )
                )
                ev = Event(
                    sequence=(last or 0) + 1,
                    investigation_id=investigation_id,
                    event_type=event_type,
                    agent_id=agent_id,
                    timestamp=_now(),
                    payload=data,
                )
                s.add(
                    EventRow(
                        investigation_id=ev.investigation_id,
                        sequence=ev.sequence,
                        event_type=ev.event_type,
                        agent_id=ev.agent_id,
                        timestamp=ev.timestamp,
                        payload=ev.payload,
                    )
                )
                if event_type == EventType.STATUS_CHANGED:
                    sc = StatusChanged.model_validate(data)
                    inv = s.get(InvestigationRow, investigation_id)
                    inv.status = sc.status
                    inv.status_reason = sc.reason
                    inv.updated_at = ev.timestamp
                    if sc.usage is not None:
                        inv.usage = sc.usage.model_dump(mode="json")
        for fn in list(self._subscribers):
            fn(ev)
        return ev

    def events(self, investigation_id: str, after_sequence: int = 0) -> list[Event]:
        with self._sessions() as s:
            rows = s.scalars(
                select(EventRow)
                .where(
                    EventRow.investigation_id == investigation_id,
                    EventRow.sequence > after_sequence,
                )
                .order_by(EventRow.sequence)
            )
            return [
                Event(
                    sequence=r.sequence,
                    investigation_id=r.investigation_id,
                    event_type=r.event_type,
                    agent_id=r.agent_id,
                    timestamp=r.timestamp,
                    payload=r.payload,
                )
                for r in rows
            ]

    # -- status helpers -----------------------------------------------------

    def set_status(
        self,
        investigation_id: str,
        status: InvestigationStatus,
        reason: str | None = None,
        **usage: Any,
    ) -> Event:
        """Record a status change. Terminal statuses are final."""
        inv = self.get_investigation(investigation_id)
        if inv is None:
            raise KeyError(investigation_id)
        if inv.status in TERMINAL_STATUSES:
            raise ValueError(f"{investigation_id} is already {inv.status}")
        return self.append(
            investigation_id,
            EventType.STATUS_CHANGED,
            AgentRole.ORCHESTRATOR,
            StatusChanged(status=status, reason=reason, usage=usage.get("usage")),
        )

    def save_verdict(self, investigation_id: str, verdict: Verdict) -> None:
        with self._sessions.begin() as s:
            inv = s.get(InvestigationRow, investigation_id)
            inv.verdict = verdict.model_dump(mode="json")
            inv.updated_at = _now()

    def fail_unfinished(self, reason: str = "backend restarted during run") -> list[str]:
        """On startup: mark every `running` investigation failed (FR-20)."""
        with self._sessions() as s:
            ids = list(
                s.scalars(
                    select(InvestigationRow.id).where(
                        InvestigationRow.status == InvestigationStatus.RUNNING
                    )
                )
            )
        for inv_id in ids:
            self.set_status(inv_id, InvestigationStatus.FAILED, reason)
        return ids

    # -- sources and evidence -----------------------------------------------

    def save_source(self, investigation_id: str, source: Source, content: str) -> None:
        with self._sessions.begin() as s:
            s.merge(
                SourceRow(
                    investigation_id=investigation_id,
                    id=source.id,
                    record=source.model_dump(mode="json"),
                    content=content,
                )
            )

    def get_source(self, investigation_id: str, source_id: str) -> tuple[Source, str] | None:
        with self._sessions() as s:
            row = s.get(SourceRow, (investigation_id, source_id))
            return None if row is None else (Source.model_validate(row.record), row.content)

    def save_evidence(self, investigation_id: str, evidence: Evidence) -> None:
        with self._sessions.begin() as s:
            s.merge(
                EvidenceRow(
                    investigation_id=investigation_id,
                    id=evidence.id,
                    source_id=evidence.source_id,
                    eligible=evidence.eligible,
                    record=evidence.model_dump(mode="json"),
                )
            )

    def get_evidence(self, investigation_id: str, evidence_id: str) -> Evidence | None:
        with self._sessions() as s:
            row = s.get(EvidenceRow, (investigation_id, evidence_id))
            return None if row is None else Evidence.model_validate(row.record)

    def list_evidence(self, investigation_id: str) -> list[Evidence]:
        with self._sessions() as s:
            rows = s.scalars(
                select(EvidenceRow).where(EvidenceRow.investigation_id == investigation_id)
            )
            return [Evidence.model_validate(r.record) for r in rows]
