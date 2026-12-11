"""Control-plane state: jobs, worker runs, the cost ledger, documents the workers'
tools retrieved (artifacts), and the human review queue. One SQLite file, separate
from each worker's own store, written only by control-plane code."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Column, Float, Integer, MetaData, String, Table, Text, create_engine, event, func, select, update,
)
from sqlalchemy.engine import Engine

from ..redact import redact
from ..store.db import create_tables

meta = MetaData()

jobs = Table(
    "jobs", meta,
    Column("id", String, primary_key=True),
    Column("claim", Text, nullable=False),
    Column("claim_id", String),            # benchmark claim ID, if any
    Column("dataset", String),
    Column("claim_date", String),
    Column("exclude_urls", Text, default="[]"),
    Column("workers", Text, nullable=False),  # JSON list of worker kinds to run
    Column("priority", Integer, default=0),
    # queued -> running -> accepted | needs_review -> resolved; or failed / cancelled
    Column("status", String, nullable=False),
    Column("decision_label", String),
    Column("decision_reason", Text),
    Column("attempts", Integer, default=0),
    Column("cancel_requested", Integer, default=0),
    Column("heartbeat_at", String),
    Column("created_at", String, nullable=False),
    Column("updated_at", String, nullable=False),
)

worker_runs = Table(
    "worker_runs", meta,
    Column("id", String, primary_key=True),
    Column("job_id", String, nullable=False, index=True),
    Column("worker", String, nullable=False),
    Column("attempt", Integer, nullable=False),
    Column("status", String, nullable=False),  # running | succeeded | failed | cancelled | interrupted
    Column("label", String),
    Column("result", Text),                    # JSON WorkerResult
    Column("error", Text),
    Column("started_at", String, nullable=False),
    Column("finished_at", String),
)

ledger = Table(
    "ledger", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("job_id", String, nullable=False, index=True),
    Column("worker", String, nullable=False),
    Column("input_tokens", Integer, default=0),
    Column("output_tokens", Integer, default=0),
    Column("cost_usd", Float, default=0.0),
    Column("at", String, nullable=False),
)

artifacts = Table(
    "artifacts", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("job_id", String, nullable=False, index=True),
    Column("worker", String, nullable=False),
    Column("source_ref", String, nullable=False),  # what citations point at
    Column("url", Text),
    Column("title", Text),
    Column("text", Text, nullable=False),          # exactly what the worker's tool returned
    Column("at", String, nullable=False),
)

reviews = Table(
    "reviews", meta,
    Column("job_id", String, primary_key=True),
    Column("reason", Text, nullable=False),
    Column("created_at", String, nullable=False),
    Column("resolved_label", String),
    Column("reviewer", String),
    Column("note", Text),
    Column("resolved_at", String),
)

TERMINAL = {"accepted", "needs_review", "resolved", "failed", "cancelled"}


def now() -> str:
    return datetime.now(UTC).isoformat()


def make_control_engine(url: str = "sqlite:///rumor_mill_control.sqlite") -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

    create_tables(meta, engine)
    return engine


class ControlStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    # -- jobs -------------------------------------------------------------------

    def add_job(self, claim: str, workers: list[str], *, claim_id: str | None = None, dataset: str | None = None,
                claim_date: str | None = None, exclude_urls: list[str] | None = None, priority: int = 0,
                job_id: str | None = None) -> str:
        jid = job_id or f"job_{uuid.uuid4().hex[:12]}"
        t = now()
        with self.engine.begin() as c:
            c.execute(jobs.insert().values(
                id=jid, claim=claim, claim_id=claim_id, dataset=dataset, claim_date=claim_date,
                exclude_urls=json.dumps(exclude_urls or []), workers=json.dumps(workers), priority=priority,
                status="queued", attempts=0, cancel_requested=0, created_at=t, updated_at=t))
        return jid

    def job(self, job_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as c:
            row = c.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
        return dict(row) if row else None

    def list_jobs(self, status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        q = select(jobs).order_by(jobs.c.created_at.desc()).limit(limit)
        if status:
            q = q.where(jobs.c.status == status)
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    def next_queued(self, n: int) -> list[dict[str, Any]]:
        q = (select(jobs).where(jobs.c.status == "queued", jobs.c.cancel_requested == 0)
             .order_by(jobs.c.priority.desc(), jobs.c.created_at).limit(n))
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    def claim_job(self, job_id: str) -> bool:
        """queued -> running, atomically; False if someone else took it or it was cancelled."""
        with self.engine.begin() as c:
            res = c.execute(update(jobs).where(jobs.c.id == job_id, jobs.c.status == "queued",
                                               jobs.c.cancel_requested == 0)
                            .values(status="running", attempts=jobs.c.attempts + 1, heartbeat_at=now(), updated_at=now()))
        return res.rowcount == 1

    def set_job(self, job_id: str, **values: Any) -> None:
        values["updated_at"] = now()
        if "decision_reason" in values:
            values["decision_reason"] = redact(values["decision_reason"])
        with self.engine.begin() as c:
            c.execute(update(jobs).where(jobs.c.id == job_id).values(**values))

    def heartbeat(self, job_id: str) -> None:
        self.set_job(job_id, heartbeat_at=now())

    # -- worker runs --------------------------------------------------------------

    def start_worker_run(self, job_id: str, worker: str) -> str:
        with self.engine.begin() as c:
            attempt = (c.execute(select(func.count()).select_from(worker_runs).where(
                worker_runs.c.job_id == job_id, worker_runs.c.worker == worker)).scalar() or 0) + 1
            rid = f"{job_id}:{worker}:{attempt}"
            c.execute(worker_runs.insert().values(id=rid, job_id=job_id, worker=worker, attempt=attempt,
                                                  status="running", started_at=now()))
        return rid

    def finish_worker_run(self, run_id: str, status: str, *, label: str | None = None,
                          result: dict | None = None, error: str | None = None) -> None:
        with self.engine.begin() as c:
            c.execute(update(worker_runs).where(worker_runs.c.id == run_id).values(
                status=status, label=label, result=json.dumps(result) if result is not None else None,
                error=redact(error), finished_at=now()))

    def worker_runs(self, job_id: str) -> list[dict[str, Any]]:
        with self.engine.connect() as c:
            rows = c.execute(select(worker_runs).where(worker_runs.c.job_id == job_id)
                             .order_by(worker_runs.c.worker, worker_runs.c.attempt)).mappings()
            return [dict(r) for r in rows]

    def succeeded_results(self, job_id: str) -> dict[str, dict]:
        """Latest succeeded result per worker: what a resumed job does not need to redo."""
        out: dict[str, dict] = {}
        for r in self.worker_runs(job_id):
            if r["status"] == "succeeded" and r["result"]:
                out[r["worker"]] = json.loads(r["result"])
        return out

    # -- ledger -------------------------------------------------------------------

    def charge(self, job_id: str, worker: str, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
        with self.engine.begin() as c:
            c.execute(ledger.insert().values(job_id=job_id, worker=worker, input_tokens=input_tokens,
                                             output_tokens=output_tokens, cost_usd=cost_usd, at=now()))

    def spent(self, job_id: str | None = None) -> float:
        q = select(func.coalesce(func.sum(ledger.c.cost_usd), 0.0))
        if job_id:
            q = q.where(ledger.c.job_id == job_id)
        with self.engine.connect() as c:
            return float(c.execute(q).scalar() or 0.0)

    def ledger_rows(self) -> list[dict[str, Any]]:
        q = (select(ledger.c.worker, func.count().label("runs"), func.sum(ledger.c.input_tokens).label("input_tokens"),
                    func.sum(ledger.c.output_tokens).label("output_tokens"), func.sum(ledger.c.cost_usd).label("cost_usd"))
             .group_by(ledger.c.worker))
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    # -- artifacts ----------------------------------------------------------------

    def save_artifact(self, job_id: str, worker: str, source_ref: str, text: str, *,
                      url: str | None = None, title: str | None = None) -> None:
        with self.engine.begin() as c:
            c.execute(artifacts.insert().values(job_id=job_id, worker=worker, source_ref=source_ref,
                                                url=url, title=title, text=text, at=now()))

    def artifact_texts(self, job_id: str, worker: str) -> dict[str, str]:
        with self.engine.connect() as c:
            rows = c.execute(select(artifacts.c.source_ref, artifacts.c.text).where(
                artifacts.c.job_id == job_id, artifacts.c.worker == worker)).all()
        return {ref: text for ref, text in rows}

    def artifact_meta(self, job_id: str, worker: str) -> dict[str, dict[str, str | None]]:
        with self.engine.connect() as c:
            rows = c.execute(select(artifacts.c.source_ref, artifacts.c.url, artifacts.c.title).where(
                artifacts.c.job_id == job_id, artifacts.c.worker == worker)).all()
        return {ref: {"url": url, "title": title} for ref, url, title in rows}

    # -- human review -------------------------------------------------------------

    def open_review(self, job_id: str, reason: str) -> None:
        reason = redact(reason)
        with self.engine.begin() as c:
            if c.execute(select(reviews.c.job_id).where(reviews.c.job_id == job_id)).first():
                c.execute(update(reviews).where(reviews.c.job_id == job_id).values(
                    reason=reason, created_at=now(), resolved_label=None, reviewer=None, note=None, resolved_at=None))
            else:
                c.execute(reviews.insert().values(job_id=job_id, reason=reason, created_at=now()))

    def reviews(self, open_only: bool = True) -> list[dict[str, Any]]:
        q = select(reviews, jobs.c.claim).join(jobs, jobs.c.id == reviews.c.job_id).order_by(reviews.c.created_at)
        if open_only:
            q = q.where(reviews.c.resolved_at.is_(None))
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(q).mappings()]

    def resolve_review(self, job_id: str, label: str, reviewer: str, note: str = "") -> None:
        with self.engine.begin() as c:
            res = c.execute(update(reviews).where(reviews.c.job_id == job_id, reviews.c.resolved_at.is_(None))
                            .values(resolved_label=label, reviewer=reviewer, note=note, resolved_at=now()))
            if res.rowcount != 1:
                raise KeyError(f"no open review for {job_id}")
            c.execute(update(jobs).where(jobs.c.id == job_id).values(
                status="resolved", decision_label=label, decision_reason=f"human review by {reviewer}: {note}".strip(),
                updated_at=now()))
