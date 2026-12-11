"""Command line for the control plane.

    cd backend
    .venv/bin/python -m rumor_mill.control submit --claim "The Great Wall is visible from space."
    .venv/bin/python -m rumor_mill.control run --llm fake --retrieval fake          # keyless
    .venv/bin/python -m rumor_mill.control status
    .venv/bin/python -m rumor_mill.control reviews
    .venv/bin/python -m rumor_mill.control resolve JOB_ID --label refuted --reviewer ceyda --note "checked NASA page"
    .venv/bin/python -m rumor_mill.control kill JOB_ID      # from another terminal, while `run` is going
    .venv/bin/python -m rumor_mill.control resume JOB_ID
    .venv/bin/python -m rumor_mill.control ledger

Real runs: --llm openai (OPENAI_API_KEY and RUMOR_MILL_PRICE_* set), --budget-usd required.
Retrieval: fake | web (app; Tavily) | fever | averitec (benchmark corpora; from a claims file).
State: --db (default $RUMOR_MILL_CONTROL_DB or sqlite:///rumor_mill_control.sqlite); the Rumor Mill
worker keeps its own investigation store in --worker-db (default $RUMOR_MILL_DB or sqlite:///rumor_mill.sqlite),
so its investigations also show up in the app's Past investigations.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from ..schemas import ConfigId
from .db import ControlStore, make_control_engine

KINDS = ["rumor_mill", "agents_sdk"]
LABELS = ["supported", "refuted", "conflicting_evidence", "insufficient_evidence"]


def retrieval_factory(kind: str):
    if kind == "fake":
        from ..devfakes import default_corpus
        return lambda job: default_corpus()
    if kind == "web":
        from ..retrieval.web import WebRetrieval
        return lambda job: WebRetrieval()
    if kind == "fever":
        from ..retrieval.fever import FeverRetrieval
        shared = FeverRetrieval()
        return lambda job: shared
    if kind == "averitec":
        from ..retrieval.averitec import AveritecRetrieval
        return lambda job: AveritecRetrieval(job["claim_id"], exclude_urls=json.loads(job.get("exclude_urls") or "[]"))
    raise SystemExit(f"unknown retrieval {kind!r}")


def build_workers(llm: str, retrieval: str, worker_db: str, config_id: str = "B4") -> dict[str, Any]:
    from ..llm.cost import Prices
    from ..store import Store, make_engine
    from .production import AgentsSdkWorker
    from .workers import RumorMillWorker

    rf = retrieval_factory(retrieval)
    store = Store(make_engine(worker_db))
    if llm == "fake":
        from ..devfakes import default_llm
        from .fakes import ScriptedSdkModel
        return {"rumor_mill": RumorMillWorker(lambda: default_llm(), rf, store, config_id=ConfigId(config_id)),
                "agents_sdk": AgentsSdkWorker(rf, model=ScriptedSdkModel())}
    if llm == "openai":
        from ..llm.openai_client import OpenAIClient
        prices = Prices.from_env()
        model = os.environ.get("RUMOR_MILL_MODEL", "gpt-5.6-luna")
        shared = OpenAIClient(model=model)
        return {"rumor_mill": RumorMillWorker(lambda: shared, rf, store, config_id=ConfigId(config_id), prices=prices),
                "agents_sdk": AgentsSdkWorker(rf, model=model, prices=prices)}
    raise SystemExit(f"unknown llm {llm!r}")


def _print_table(rows: list[dict[str, Any]], cols: list[str]) -> None:
    if not rows:
        print("(none)")
        return
    width = {c: max(len(c), *(len(str(r.get(c) or "")[:70]) for r in rows)) for c in cols}
    print("  ".join(c.ljust(width[c]) for c in cols))
    for r in rows:
        print("  ".join(str(r.get(c) or "")[:70].ljust(width[c]) for c in cols))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m rumor_mill.control", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("RUMOR_MILL_CONTROL_DB", "sqlite:///rumor_mill_control.sqlite"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("submit", help="queue claims")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--claim")
    g.add_argument("--claims", type=Path, help="JSONL of {claim, claim_id?, dataset?, claim_date?, exclude_urls?}")
    s.add_argument("--workers", nargs="+", choices=KINDS, default=KINDS)
    s.add_argument("--priority", type=int, default=0)

    r = sub.add_parser("run", help="dispatch queued jobs until the queue is empty")
    r.add_argument("--llm", choices=["fake", "openai"], default="fake")
    r.add_argument("--retrieval", choices=["fake", "web", "fever", "averitec"], default="fake")
    r.add_argument("--worker-db", default=os.environ.get("RUMOR_MILL_DB", "sqlite:///rumor_mill.sqlite"))
    r.add_argument("--config", default="B4", help="Rumor Mill worker config (B3 or B4)")
    r.add_argument("--concurrency", type=int, default=2)
    r.add_argument("--budget-usd", type=float, default=None)
    r.add_argument("--est-cost-per-job", type=float, default=0.08, help="USD; checked against the budget before each job")
    r.add_argument("--worker-timeout", type=float, default=600)

    st = sub.add_parser("status", help="jobs, worker runs, spend")
    st.add_argument("--job")
    sub.add_parser("watch", help="print status every 2 s until the queue is empty")
    for name in ("kill", "resume"):
        sub.add_parser(name).add_argument("job_id")
    sub.add_parser("reviews", help="open human reviews")
    rs = sub.add_parser("resolve", help="close a review with a human decision")
    rs.add_argument("job_id")
    rs.add_argument("--label", required=True, choices=LABELS)
    rs.add_argument("--reviewer", required=True)
    rs.add_argument("--note", default="")
    sub.add_parser("ledger", help="spend per worker kind")
    ex = sub.add_parser("export-reviews", help="resolved reviews as labelled dev cases (JSONL): the feedback loop")
    ex.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    store = ControlStore(make_control_engine(args.db))
    from .plane import ControlPlane

    if args.cmd == "submit":
        plane = ControlPlane(store, {k: None for k in KINDS})  # type: ignore[misc]
        rows = ([{"claim": args.claim}] if args.claim else
                [json.loads(line) for line in args.claims.read_text().splitlines() if line.strip()])
        for row in rows:
            if {"label", "gold", "evidence", "qa"} & set(row):
                raise SystemExit(f"claims must not carry gold fields (claim {row.get('claim_id')})")
            jid = plane.submit(row["claim"], args.workers, claim_id=row.get("claim_id"), dataset=row.get("dataset"),
                               claim_date=row.get("claim_date"), exclude_urls=row.get("exclude_urls"),
                               priority=args.priority)
            print(jid)
    elif args.cmd == "run":
        if args.llm == "openai" and args.budget_usd is None:
            raise SystemExit("--budget-usd is required for real model runs")
        workers = build_workers(args.llm, args.retrieval, args.worker_db, args.config)
        plane = ControlPlane(store, workers, concurrency=args.concurrency, budget_usd=args.budget_usd,
                             est_cost_per_job=args.est_cost_per_job, worker_timeout_s=args.worker_timeout,
                             on_event=lambda line: print(line, flush=True))
        print(json.dumps(asyncio.run(plane.run()), indent=2))
    elif args.cmd == "status":
        if args.job:
            print(json.dumps(store.job(args.job), indent=2, default=str))
            _print_table(store.worker_runs(args.job), ["worker", "attempt", "status", "label", "error"])
        else:
            _print_table(store.list_jobs(), ["id", "status", "decision_label", "attempts", "claim"])
            print(f"spent ${store.spent():.4f}")
    elif args.cmd == "watch":
        import time
        while True:
            jobs = store.list_jobs(limit=10_000)
            counts: dict[str, int] = {}
            for j in jobs:
                counts[j["status"]] = counts.get(j["status"], 0) + 1
            print(json.dumps({"jobs": counts, "spent_usd": round(store.spent(), 4)}), flush=True)
            if not counts.get("queued") and not counts.get("running"):
                break
            time.sleep(2)
    elif args.cmd in ("kill", "resume"):
        plane = ControlPlane(store, {k: None for k in KINDS})  # type: ignore[misc]
        getattr(plane, args.cmd)(args.job_id)
        print(f"{args.job_id}: {store.job(args.job_id)['status']}")
    elif args.cmd == "reviews":
        _print_table(store.reviews(), ["job_id", "reason", "claim"])
    elif args.cmd == "resolve":
        store.resolve_review(args.job_id, args.label, args.reviewer, args.note)
        print(f"{args.job_id}: resolved as {args.label} by {args.reviewer}")
    elif args.cmd == "export-reviews":
        rows = []
        for rv in store.reviews(open_only=False):
            if not rv["resolved_at"]:
                continue
            job = store.job(rv["job_id"])
            runs = {r["worker"]: r["label"] for r in store.worker_runs(rv["job_id"]) if r["status"] == "succeeded"}
            rows.append({"claim": job["claim"], "claim_id": job["claim_id"] or rv["job_id"], "label": rv["resolved_label"],
                         "why_escalated": rv["reason"], "worker_labels": runs, "reviewer": rv["reviewer"],
                         "note": rv["note"], "resolved_at": rv["resolved_at"]})
        args.out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        print(f"{len(rows)} resolved reviews -> {args.out} (gold labels: keep this file out of anything a worker reads)")
    elif args.cmd == "ledger":
        _print_table(store.ledger_rows(), ["worker", "runs", "input_tokens", "output_tokens", "cost_usd"])
        print(f"total ${store.spent():.4f}")


if __name__ == "__main__":
    main(sys.argv[1:])
