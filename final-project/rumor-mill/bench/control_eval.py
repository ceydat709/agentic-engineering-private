"""Control-plane evaluation: does "two workers + verification gate + human escalation"
beat either worker alone, and how consistent is it across repeated runs (pass^k)?

    backend/.venv/bin/python -m bench.control_eval --dataset averitec \\
        --claims bench/samples/averitec_test_claims.jsonl --gold bench/samples/averitec_test_gold.jsonl \\
        --replay bench/results/test/averitec/runs.jsonl --llm openai --budget-usd 1.5 \\
        --out bench/results/control/averitec

Workers:
- rumor_mill: *replayed* from recorded B4 runs (`--replay`, no new spend). Its citations
  are re-opened through the benchmark adapter and re-verified by the gate like any
  live result. With `--repeats k`, repeat r replays the record with repeat r
  (run B4 with `bench.harness --repeats k` first; see bench/run_reliability.sh).
- agents_sdk: the production-harness worker, run live (or `--llm fake`).

Every job is `<dataset>:<claim_id>:r<repeat>` in `<out>/control.sqlite`, so reruns skip
finished jobs (resume) and a later `--repeats 3` run reuses the r1 jobs.
Writes `<out>/results.json` and `<out>/results.md`. Gold labels are read only here,
after the runs, never by a worker.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

RUMOR_MILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUMOR_MILL / "backend"))

from bench.scorer import load_jsonl, mapped  # noqa: E402
from rumor_mill.control import ControlPlane, ControlStore, make_control_engine  # noqa: E402
from rumor_mill.control.workers import Citation, WorkerError, WorkerResult, WorkerUsage  # noqa: E402
from rumor_mill.retrieval.base import SearchResult  # noqa: E402


class ReplayWorker:
    """The Rumor Mill worker's answer, taken from a recorded benchmark run. The
    documents behind its citations are re-opened through the benchmark adapter, so
    the gate verifies the quotes against the corpus, not against the record."""

    kind = "rumor_mill"

    def __init__(self, records: list[dict[str, Any]], config_id: str, retrieval_factory) -> None:
        self.by_key = {(r["claim_id"], r["repeat"]): r for r in records if r["config_id"] == config_id}
        self.retrieval_factory = retrieval_factory

    async def run(self, job, save_artifact) -> WorkerResult:
        repeat = int(job["id"].rsplit(":r", 1)[1])
        rec = self.by_key.get((job["claim_id"], repeat))
        if rec is None:
            raise WorkerError(f"no recorded run for claim {job['claim_id']} repeat {repeat}")
        usage = WorkerUsage(input_tokens=rec["usage"]["input_tokens"], output_tokens=rec["usage"]["output_tokens"],
                            cost_usd=0.0)  # already paid for in the benchmark; recorded cost is reported separately
        if not rec["label"]:
            return WorkerResult(worker=self.kind, status="inconclusive", usage=usage, trace_ref=rec["investigation_id"])
        retrieval = self.retrieval_factory(job)
        cites = []
        for i, c in enumerate(rec["citations"]):
            doc_id = c.get("page_id")
            if not doc_id or not c.get("quote"):
                continue
            doc = await retrieval.open(SearchResult(result_id=f"replay{i}", benchmark_doc_id=doc_id, url=doc_id))
            if doc is None:
                continue  # the gate will see the missing citation
            save_artifact(f"replay{i}", doc.text, url=doc_id)
            cites.append(Citation(source_ref=f"replay{i}", quote=c["quote"]))
        return WorkerResult(worker=self.kind, status="succeeded", label=rec["label"], citations=cites, usage=usage,
                            trace_ref=rec["investigation_id"])


def export_rows(store: ControlStore, dataset: str) -> list[dict[str, Any]]:
    """One row per job: what the control plane decided and what each worker said
    (product labels), plus spend. Committed as control_runs.jsonl; scoring reads only this."""
    rows = []
    for j in sorted((j for j in store.list_jobs(limit=100_000) if j["dataset"] == dataset), key=lambda j: j["id"]):
        latest = {r["worker"]: r for r in store.worker_runs(j["id"])}
        rows.append({
            "job_id": j["id"], "claim_id": j["claim_id"], "repeat": int(j["id"].rsplit(":r", 1)[1]),
            "status": j["status"], "decision_label": j["decision_label"], "decision_reason": j["decision_reason"],
            "workers": {w: {"status": r["status"], "label": r["label"], "attempt": r["attempt"]} for w, r in latest.items()},
            "cost_usd": round(store.spent(j["id"]), 6),
        })
    return rows


def score(store: ControlStore | list[dict[str, Any]], dataset: str, gold: dict[str, str],
          replay_cost: dict[str, float]) -> dict[str, Any]:
    job_rows = export_rows(store, dataset) if isinstance(store, ControlStore) else store
    reasons: dict[str, int] = defaultdict(int)  # repeat 1, matching the table above them
    reasons_all: dict[str, int] = defaultdict(int)
    per_claim: dict[str, list[dict]] = defaultdict(list)
    sdk_cost = [row["cost_usd"] for row in job_rows]
    for j in job_rows:
        g = gold[j["claim_id"]]
        lab = {w: (mapped(dataset, r["label"]) if r["status"] == "succeeded" and r["label"] else None)
               for w, r in j["workers"].items()}
        decided = mapped(dataset, j["decision_label"]) if j["status"] == "accepted" else None
        if j["status"] == "needs_review":
            reasons_all[j["decision_reason"].split(":")[0]] += 1
            if j["repeat"] == 1:
                reasons[j["decision_reason"].split(":")[0]] += 1
        per_claim[j["claim_id"]].append({
            "repeat": j["repeat"], "status": j["status"], "gold": g,
            "rumor_mill": lab.get("rumor_mill"), "agents_sdk": lab.get("agents_sdk"), "accepted_label": decided})
    first = [runs[0] for runs in (sorted(v, key=lambda x: x["repeat"]) for v in per_claim.values())]
    n = len(first)
    acc = lambda key: sum(x[key] == x["gold"] for x in first)  # noqa: E731
    accepted = [x for x in first if x["status"] == "accepted"]
    escalated = [x for x in first if x["status"] == "needs_review"]
    rows = {
        "n_claims": n,
        "rumor_mill_correct": acc("rumor_mill"),
        "agents_sdk_correct": acc("agents_sdk"),
        "accepted": len(accepted),
        "accepted_correct": sum(x["accepted_label"] == x["gold"] for x in accepted),
        "escalated": len(escalated),
        "escalated_rumor_mill_correct": sum(x["rumor_mill"] == x["gold"] for x in escalated),
        "escalated_agents_sdk_correct": sum(x["agents_sdk"] == x["gold"] for x in escalated),
        "escalation_reasons": dict(reasons),
        # A system that auto-accepts agreements and falls back to the Rumor Mill label on
        # escalations (no human): what the gate costs or buys without a person.
        "fallback_correct": sum((x["accepted_label"] if x["status"] == "accepted" else x["rumor_mill"]) == x["gold"] for x in first),
    }
    # Replayed Rumor Mill runs charge $0, so a job's spend is the Agents SDK worker's.
    rows["agents_sdk_cost_per_run"] = round(sum(sdk_cost) / max(1, len(sdk_cost)), 4)
    rows["rumor_mill_recorded_cost_per_run"] = round(sum(replay_cost.values()) / max(1, len(replay_cost)), 4)

    k = min((len(v) for v in per_claim.values()), default=1)
    if k > 1:
        def passk(pred, ok=None) -> dict[str, Any]:
            ok = ok or (lambda x: pred(x) == x["gold"])
            runs = [sorted(v, key=lambda y: y["repeat"])[:k] for v in per_claim.values()]
            all_ok = sum(all(ok(x) for x in v) for v in runs)
            same = sum(len({pred(x) for x in v}) == 1 for v in runs)
            mean = sum(ok(x) for v in runs for x in v)
            return {"pass^1": round(mean / (k * len(per_claim)), 4), f"pass^{k}": round(all_ok / len(per_claim), 4),
                    "same_answer_all_runs": round(same / len(per_claim), 4)}
        rows["reliability"] = {
            "k": k, "claims": len(per_claim),
            "rumor_mill": passk(lambda x: x["rumor_mill"]),
            "agents_sdk": passk(lambda x: x["agents_sdk"]),
            # the control plane's autonomous output: right only if accepted with the right label
            "control_plane_auto": passk(lambda x: x["accepted_label"]),
            # Added after the first results (the pre-registered "decision" row scored every
            # escalation as wrong, so it always equalled the row above): a run is safe if the plane
            # did not put out a wrong label on its own, i.e. it was right or it asked a person.
            "control_plane_safe": passk(lambda x: x["accepted_label"] or "ESCALATED",
                                        ok=lambda x: x["accepted_label"] in (None, x["gold"])),
        }
        rows["reliability"]["escalation_reasons_all_runs"] = dict(reasons_all)
    return rows


def to_markdown(dataset: str, r: dict[str, Any]) -> str:
    n = r["n_claims"]
    pct = lambda a, b: f"{a}/{b} ({a / b:.0%})" if b else "0/0"  # noqa: E731
    out = [f"# Control plane on {dataset} test claims", "",
           "Generated by `bench/control_eval.py`; regenerate rather than edit.", "",
           "| System | Correct | Notes |", "|---|---|---|",
           f"| Rumor Mill worker alone (B4) | {pct(r['rumor_mill_correct'], n)} | ${r['rumor_mill_recorded_cost_per_run']}/claim |",
           f"| Agents SDK worker alone | {pct(r['agents_sdk_correct'], n)} | ${r['agents_sdk_cost_per_run']}/claim |",
           f"| **Control plane, auto-accepted** | **{pct(r['accepted_correct'], r['accepted'])}** of accepted | accepts {pct(r['accepted'], n)} of claims |",
           f"| Control plane, escalated to a person | {r['escalated']} claims | Rumor Mill right on {r['escalated_rumor_mill_correct']}, SDK on {r['escalated_agents_sdk_correct']} |",
           f"| Gate + Rumor Mill fallback, no person | {pct(r['fallback_correct'], n)} | |", "",
           "Escalation reasons: " + (", ".join(f"{k}: {v}" for k, v in r["escalation_reasons"].items()) or "none"), ""]
    if "reliability" in r:
        rel = r["reliability"]
        pk = f"pass^{rel['k']}"
        out += [f"## Reliability over {rel['k']} runs of the same {rel['claims']} claims", "",
                f"| System | pass^1 | {pk} | Same answer every run |", "|---|---|---|---|"]
        for key, name in [("rumor_mill", "Rumor Mill worker (B4)"), ("agents_sdk", "Agents SDK worker"),
                          ("control_plane_auto", "Control plane, right and auto-accepted"),
                          ("control_plane_safe", "Control plane, never wrong on its own (right, or asked a person)")]:
            v = rel[key]
            same = "–" if key == "control_plane_auto" else f"{v['same_answer_all_runs']:.2f}"
            out.append(f"| {name} | {v['pass^1']:.2f} | {v[pk]:.2f} | {same} |")
        out += ["", "Same answer for the control plane = same decision (the same accepted label, or escalated) "
                "on every run. The last row was added after the first results; see plan/5.",
                "Escalation reasons over all runs: "
                + (", ".join(f"{k}: {v}" for k, v in rel["escalation_reasons_all_runs"].items()) or "none"), ""]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, choices=["fever", "averitec"])
    ap.add_argument("--claims", type=Path, required=True)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--replay", type=Path, required=True, help="runs.jsonl with the Rumor Mill worker's recorded runs")
    ap.add_argument("--replay-config", default="B4")
    ap.add_argument("--llm", choices=["fake", "openai"], default="fake")
    ap.add_argument("--retrieval", choices=["fake"], default=None, help="override the dataset's adapter (tests)")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None, help="first N claims only")
    ap.add_argument("--budget-usd", type=float, default=None)
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--check", action="store_true",
                    help="recompute results from the committed control_runs.jsonl and fail if they differ")
    ap.add_argument("--rescore", action="store_true", help="rewrite results from the committed control_runs.jsonl")
    args = ap.parse_args(argv)
    gold = {g["claim_id"]: g["label"] for g in load_jsonl(args.gold) if g["dataset"] == args.dataset}
    records = load_jsonl(args.replay)
    claims = [json.loads(line) for line in args.claims.read_text().splitlines() if line.strip()][: args.limit]
    ids = {c["claim_id"] for c in claims}
    replay_cost = {r["key"]: r["usage"].get("cost_usd", 0.0) for r in records
                   if r["config_id"] == args.replay_config and r["claim_id"] in ids and r["repeat"] == 1}
    if args.rescore:  # rebuild the tables from the committed rows after a scoring change; no model calls
        result = score(load_jsonl(args.out / "control_runs.jsonl"), args.dataset, gold, replay_cost)
        (args.out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        (args.out / "results.md").write_text(to_markdown(args.dataset, result))
        print(to_markdown(args.dataset, result))
        return
    if args.check:
        result = score(load_jsonl(args.out / "control_runs.jsonl"), args.dataset, gold, replay_cost)
        same = (args.out / "results.json").read_text() == json.dumps(result, indent=2, sort_keys=True) + "\n"
        raise SystemExit(0 if same else "committed control-plane results differ from control_runs.jsonl")
    if args.llm == "openai" and args.budget_usd is None:
        raise SystemExit("--budget-usd is required for real model runs")
    try:  # fail before any job, not 50 failed SDK runs later
        import agents  # noqa: F401
    except ImportError:
        raise SystemExit("openai-agents is not installed in this environment: "
                         "uv pip install --python backend/.venv/bin/python -e 'backend[dev]'")

    from rumor_mill.control.cli import retrieval_factory
    from rumor_mill.control.production import AgentsSdkWorker
    from rumor_mill.llm.cost import Prices

    rf = retrieval_factory(args.retrieval or args.dataset)
    if any({"label", "qa", "evidence"} & set(c) for c in claims):
        raise SystemExit("claims file carries gold fields")
    if args.llm == "fake":
        from rumor_mill.control.fakes import ScriptedSdkModel
        sdk = AgentsSdkWorker(rf, model=ScriptedSdkModel())
    else:
        sdk = AgentsSdkWorker(rf, model="gpt-5.6-luna", prices=Prices.from_env())
    args.out.mkdir(parents=True, exist_ok=True)
    store = ControlStore(make_control_engine(f"sqlite:///{args.out}/control.sqlite"))
    plane = ControlPlane(store, {"rumor_mill": ReplayWorker(records, args.replay_config, rf), "agents_sdk": sdk},
                         concurrency=args.concurrency, budget_usd=args.budget_usd,
                         est_cost_per_job=0.03 if args.llm == "openai" else 0.0, on_event=lambda s: print(s, flush=True))
    for repeat in range(1, args.repeats + 1):
        for c in claims:
            jid = f"{args.dataset}:{c['claim_id']}:r{repeat}"
            if store.job(jid) is None:
                plane.submit(c["claim"], claim_id=c["claim_id"], dataset=args.dataset, claim_date=c.get("claim_date"),
                             exclude_urls=c.get("exclude_urls"), job_id=jid)
    status = asyncio.run(plane.run())
    print(json.dumps(status, indent=2))

    rows = export_rows(store, args.dataset)
    (args.out / "control_runs.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    result = score(rows, args.dataset, gold, replay_cost)
    (args.out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    md = to_markdown(args.dataset, result)
    (args.out / "results.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
