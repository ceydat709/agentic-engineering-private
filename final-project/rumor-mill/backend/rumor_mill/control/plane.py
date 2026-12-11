"""The control plane: dispatches each job to its workers, owns their lifecycle,
keeps the cost ledger, runs the fan-in gate, and escalates to a person.

Lifecycle
- start: `run()` claims queued jobs (priority, then age) up to `concurrency` at a time;
  each job's workers run in parallel, each in its own task with a timeout.
- watch: a heartbeat task updates the job every `heartbeat_s`; `status()` and the CLI
  show jobs, worker runs, spend and open reviews; `on_event` gets a line per change.
- kill: `kill(job_id)` (any process) sets cancel_requested; the running plane sees it at
  the next heartbeat and cancels the job's tasks. Worker runs end `cancelled`, the job
  `cancelled`. Queued jobs are cancelled immediately.
- resume: `recover()` (run at startup) puts jobs left `running` by a dead process back in
  the queue and marks their unfinished worker runs `interrupted`; `resume(job_id)` requeues
  a failed or cancelled job. Either way, workers that already succeeded for the job are
  not run again: their stored results go straight to the gate.

Budget
- Every worker run is charged to the ledger, failed ones included. Before claiming a job,
  the plane checks `spent + est_cost_per_job <= budget_usd`; otherwise it stops
  dispatching and leaves the rest queued.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from ..redact import redact
from . import gate
from .db import ControlStore
from .workers import Worker, WorkerError, WorkerResult


class ControlPlane:
    def __init__(self, store: ControlStore, workers: dict[str, Worker], *, concurrency: int = 2,
                 budget_usd: float | None = None, est_cost_per_job: float = 0.0, worker_timeout_s: float = 600,
                 heartbeat_s: float = 2.0, on_event: Callable[[str], None] | None = None) -> None:
        self.store, self.workers = store, workers
        self.concurrency, self.budget_usd, self.est_cost_per_job = concurrency, budget_usd, est_cost_per_job
        self.worker_timeout_s, self.heartbeat_s = worker_timeout_s, heartbeat_s
        self.on_event = on_event or (lambda line: None)
        self.tasks: dict[str, asyncio.Task] = {}
        self.stopped_reason: str | None = None

    # -- commands -------------------------------------------------------------------

    def submit(self, claim: str, workers: list[str] | None = None, **kw: Any) -> str:
        kinds = workers or list(self.workers)
        unknown = set(kinds) - set(self.workers)
        if unknown:
            raise ValueError(f"unknown worker kinds {sorted(unknown)}; have {sorted(self.workers)}")
        jid = self.store.add_job(claim, kinds, **kw)
        self.on_event(f"{jid} queued ({', '.join(kinds)})")
        return jid

    def kill(self, job_id: str) -> None:
        job = self.store.job(job_id)
        if job is None:
            raise KeyError(job_id)
        if job["status"] == "queued":
            self.store.set_job(job_id, status="cancelled", cancel_requested=1, decision_reason="killed before start")
        else:
            self.store.set_job(job_id, cancel_requested=1)
        task = self.tasks.get(job_id)
        if task:
            task.cancel()
        self.on_event(f"{job_id} kill requested")

    def resume(self, job_id: str) -> None:
        job = self.store.job(job_id)
        if job is None:
            raise KeyError(job_id)
        if job["status"] not in ("failed", "cancelled"):
            raise ValueError(f"{job_id} is {job['status']}; only failed or cancelled jobs can be resumed")
        self.store.set_job(job_id, status="queued", cancel_requested=0, decision_reason=None)
        self.on_event(f"{job_id} resumed")

    def recover(self, stale_after_s: float | None = None) -> list[str]:
        """Requeue jobs a dead process left `running` (all of them, or only those whose
        heartbeat is older than `stale_after_s`)."""
        cutoff = datetime.now(UTC) - timedelta(seconds=stale_after_s) if stale_after_s else None
        requeued = []
        for job in self.store.list_jobs(status="running", limit=10_000):
            if cutoff and job["heartbeat_at"] and datetime.fromisoformat(job["heartbeat_at"]) > cutoff:
                continue
            for run in self.store.worker_runs(job["id"]):
                if run["status"] == "running":
                    self.store.finish_worker_run(run["id"], "interrupted", error="control plane stopped during run")
            self.store.set_job(job["id"], status="queued")
            requeued.append(job["id"])
            self.on_event(f"{job['id']} recovered: back in the queue")
        return requeued

    def status(self) -> dict[str, Any]:
        jobs = self.store.list_jobs(limit=10_000)
        counts: dict[str, int] = {}
        for j in jobs:
            counts[j["status"]] = counts.get(j["status"], 0) + 1
        return {"jobs": counts, "spent_usd": round(self.store.spent(), 4), "budget_usd": self.budget_usd,
                "open_reviews": len(self.store.reviews()), "stopped_reason": self.stopped_reason}

    # -- dispatch -------------------------------------------------------------------

    async def run(self, *, until_idle: bool = True, poll_s: float = 0.2, recover: bool = True) -> dict[str, Any]:
        if recover:
            self.recover()
        self.stopped_reason = None
        while True:
            self.tasks = {j: t for j, t in self.tasks.items() if not t.done()}
            free = self.concurrency - len(self.tasks)
            started = 0
            if free > 0 and self.stopped_reason is None:
                for job in self.store.next_queued(free):
                    if self.budget_usd is not None and self.store.spent() + self.est_cost_per_job > self.budget_usd:
                        self.stopped_reason = (f"budget: spent ${self.store.spent():.4f} of ${self.budget_usd:.2f}; "
                                               f"not starting jobs estimated at ${self.est_cost_per_job:.4f}")
                        self.on_event(self.stopped_reason)
                        break
                    if self.store.claim_job(job["id"]):
                        self.tasks[job["id"]] = asyncio.create_task(self._run_job(job["id"]))
                        started += 1
            if until_idle and not self.tasks and (started == 0 and (self.stopped_reason or not self.store.next_queued(1))):
                break
            await asyncio.sleep(poll_s)
        return self.status()

    async def _heartbeat(self, job_id: str) -> None:
        while True:
            await asyncio.sleep(self.heartbeat_s)
            self.store.heartbeat(job_id)
            job = self.store.job(job_id)
            if job and job["cancel_requested"]:
                task = self.tasks.get(job_id)
                if task:
                    task.cancel()
                return

    async def _run_job(self, job_id: str) -> None:
        job = self.store.job(job_id)
        requested: list[str] = json.loads(job["workers"])
        done = {w: WorkerResult.model_validate(r) for w, r in self.store.succeeded_results(job_id).items() if w in requested}
        todo = [w for w in requested if w not in done]
        self.on_event(f"{job_id} started (attempt {job['attempts']}): running {', '.join(todo) or 'nothing'}"
                      + (f"; reusing {', '.join(done)}" if done else ""))
        beat = asyncio.create_task(self._heartbeat(job_id))
        errors: dict[str, str] = {}
        try:
            outs = await asyncio.gather(*(self._run_worker(job, w) for w in todo), return_exceptions=True)
            for w, out in zip(todo, outs):
                if isinstance(out, BaseException):
                    if isinstance(out, asyncio.CancelledError):
                        raise out
                    errors[w] = str(out)
                else:
                    done[w] = out
            texts = {w: self.store.artifact_texts(job_id, w) for w in requested}
            decision = gate.decide(requested, done, texts, errors)
            if decision.status == "accepted":
                self.store.set_job(job_id, status="accepted", decision_label=decision.label, decision_reason=decision.reason)
            else:
                self.store.set_job(job_id, status="needs_review", decision_label=decision.label,
                                   decision_reason=decision.reason)
                self.store.open_review(job_id, decision.reason)
            self.on_event(f"{job_id} {decision.status}: {decision.reason}")
        except asyncio.CancelledError:
            self.store.set_job(job_id, status="cancelled", decision_reason="killed while running")
            self.on_event(f"{job_id} cancelled")
        except Exception as e:  # noqa: BLE001 - a job must always end in a status
            self.store.set_job(job_id, status="failed", decision_reason=f"control plane error: {e}")
            self.on_event(redact(f"{job_id} failed: {e}"))
        finally:
            beat.cancel()

    async def _run_worker(self, job: dict[str, Any], kind: str) -> WorkerResult:
        run_id = self.store.start_worker_run(job["id"], kind)

        def save_artifact(source_ref: str, text: str, *, url: str | None = None, title: str | None = None) -> None:
            # Namespaced by run, so a resumed job can't confuse two attempts' documents.
            self.store.save_artifact(job["id"], kind, f"{run_id}|{source_ref}", text, url=url, title=title)

        try:
            result = await asyncio.wait_for(self.workers[kind].run(job, save_artifact), self.worker_timeout_s)
        except asyncio.CancelledError:
            self.store.finish_worker_run(run_id, "cancelled", error="killed")
            raise
        except TimeoutError:
            self.store.finish_worker_run(run_id, "failed", error=f"timed out after {self.worker_timeout_s}s")
            self.store.charge(job["id"], kind, 0, 0, 0.0)
            raise WorkerError(f"timed out after {self.worker_timeout_s}s") from None
        except WorkerError as e:
            self.store.charge(job["id"], kind, e.usage.input_tokens, e.usage.output_tokens, e.usage.cost_usd)
            self.store.finish_worker_run(run_id, "failed", error=str(e))
            raise
        except Exception as e:  # noqa: BLE001
            self.store.finish_worker_run(run_id, "failed", error=f"{type(e).__name__}: {e}")
            raise WorkerError(f"{type(e).__name__}: {e}") from e
        for c in result.citations:
            c.source_ref = f"{run_id}|{c.source_ref}"
        self.store.charge(job["id"], kind, result.usage.input_tokens, result.usage.output_tokens, result.usage.cost_usd)
        self.store.finish_worker_run(run_id, "succeeded", label=str(result.label) if result.label else None,
                                     result=result.model_dump(mode="json"))
        self.on_event(f"{job['id']} {kind} finished: {result.label or result.status} (${result.usage.cost_usd:.4f})")
        return result
