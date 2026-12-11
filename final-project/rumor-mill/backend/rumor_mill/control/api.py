"""HTTP routes for the control plane, mounted by the app at /api/control, and the
in-app dispatcher. The review routes are the human escalation path: a person sees
both workers' verdicts with their verified quotes and decides.

    POST /api/control/jobs                 {"claim": "...", "workers": ["rumor_mill", "agents_sdk"]?}
    GET  /api/control/jobs                 newest first, with each worker's latest run
    GET  /api/control/jobs/{id}            job, worker results with citations and their sources
    POST /api/control/jobs/{id}/kill       cancel (queued or running)
    POST /api/control/jobs/{id}/resume     requeue a failed or cancelled job
    GET  /api/control/reviews              open reviews
    POST /api/control/reviews/{id}         {"label": "...", "reviewer": "...", "note": "..."}
    GET  /api/control/ledger               spend per worker kind, total, budget
"""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .db import ControlStore
from .plane import ControlPlane

Label = Literal["supported", "refuted", "conflicting_evidence", "insufficient_evidence"]


class SubmitRequest(BaseModel):
    claim: str = Field(min_length=3, max_length=1000)
    workers: list[str] | None = None


class ResolveRequest(BaseModel):
    label: Label
    reviewer: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=2000)


def _latest_runs(store: ControlStore, job_id: str) -> list[dict[str, Any]]:
    latest: dict[str, dict] = {}
    for r in store.worker_runs(job_id):
        latest[r["worker"]] = r
    out = []
    for w, r in latest.items():
        res = json.loads(r["result"]) if r["result"] else {}
        out.append({"worker": w, "attempt": r["attempt"], "status": r["status"], "label": r["label"],
                    "error": r["error"], "trace_ref": res.get("trace_ref")})
    return out


def control_router(store: ControlStore, plane: ControlPlane) -> APIRouter:
    r = APIRouter(prefix="/api/control")

    def _job(job_id: str) -> dict[str, Any]:
        job = store.job(job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        return job

    def _summary(job: dict[str, Any]) -> dict[str, Any]:
        return {k: job[k] for k in ("id", "claim", "status", "decision_label", "decision_reason", "attempts",
                                    "created_at", "updated_at")} | {"workers": _latest_runs(store, job["id"])}

    @r.post("/jobs", status_code=201)
    async def submit(body: SubmitRequest) -> dict:
        try:
            return {"id": plane.submit(body.claim, body.workers)}
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @r.get("/jobs")
    async def jobs() -> list[dict]:
        return [_summary(j) for j in store.list_jobs(limit=100)]

    @r.get("/jobs/{job_id}")
    async def job(job_id: str) -> dict:
        j = _job(job_id)
        results = []
        for run in _latest_runs(store, job_id):
            full = next((x for x in reversed(store.worker_runs(job_id)) if x["worker"] == run["worker"]), None)
            res = json.loads(full["result"]) if full and full["result"] else {}
            meta = store.artifact_meta(job_id, run["worker"])
            cites = [{"quote": c["quote"], "verified_in": c["source_ref"], **meta.get(c["source_ref"], {})}
                     for c in res.get("citations", [])]
            results.append(run | {"rationale": res.get("rationale"), "flags": res.get("flags", []),
                                  "cost_usd": res.get("usage", {}).get("cost_usd"), "citations": cites})
        review = next((rv for rv in store.reviews(open_only=False) if rv["job_id"] == job_id), None)
        return _summary(j) | {"results": results, "review": review}

    @r.post("/jobs/{job_id}/kill")
    async def kill(job_id: str) -> dict:
        _job(job_id)
        plane.kill(job_id)
        return _summary(_job(job_id))

    @r.post("/jobs/{job_id}/resume")
    async def resume(job_id: str) -> dict:
        _job(job_id)
        try:
            plane.resume(job_id)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        return _summary(_job(job_id))

    @r.get("/reviews")
    async def reviews() -> list[dict]:
        return store.reviews()

    @r.post("/reviews/{job_id}")
    async def resolve(job_id: str, body: ResolveRequest) -> dict:
        try:
            store.resolve_review(job_id, body.label, body.reviewer, body.note)
        except KeyError:
            raise HTTPException(409, "no open review for this job") from None
        return _summary(_job(job_id))

    @r.get("/ledger")
    async def ledger() -> dict:
        return {"by_worker": store.ledger_rows(), "spent_usd": round(store.spent(), 4),
                "budget_usd": plane.budget_usd, "stopped_reason": plane.stopped_reason}

    return r
