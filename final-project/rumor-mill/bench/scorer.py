"""Scorer: the only code that reads gold labels. Turns run records into the
results table (FR-30, FR-31, AC-9).

    backend/.venv/bin/python -m bench.scorer \
        --runs bench/runs/heldout/runs.jsonl --gold bench/samples/heldout_gold.jsonl \
        --out bench/results/heldout

Writes results.json and results.md. The table is a pure function of the two
input files, so anyone can regenerate it and compare with the committed copy.

Gold file, one JSON object per line:
    {"claim_id": ..., "dataset": "fever" | "averitec", "label": <benchmark label>,
     "evidence": [[[page_id, sentence_id], ...], ...]}   # FEVER only: evidence groups
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

# FR-30. The original Rumor Mill label is kept in every record; mapping happens only here.
LABEL_MAP = {
    "fever": {
        "supported": "SUPPORTS",
        "refuted": "REFUTES",
        "insufficient_evidence": "NOT ENOUGH INFO",
        "conflicting_evidence": "NOT ENOUGH INFO",
    },
    "averitec": {
        "supported": "Supported",
        "refuted": "Refuted",
        "insufficient_evidence": "Not Enough Evidence",
        "conflicting_evidence": "Conflicting Evidence/Cherrypicking",  # spelled as in the dataset
    },
}
LABELS = {ds: sorted(set(m.values())) for ds, m in LABEL_MAP.items()}
# The label a run counts as when it produced no verdict (failed/inconclusive):
# it is scored as wrong, never silently dropped.
NO_VERDICT = "NO VERDICT"
ACCEPTED = {"completed", "inconclusive"}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def final_records(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The last attempt for each job; earlier attempts only count toward cost."""
    latest: dict[str, dict[str, Any]] = {}
    for r in runs:
        if r["key"] not in latest or r["attempt"] >= latest[r["key"]]["attempt"]:
            latest[r["key"]] = r
    return list(latest.values())


def mapped(dataset: str, label: str | None) -> str:
    return LABEL_MAP[dataset].get(label or "", NO_VERDICT)


def macro_f1(pairs: list[tuple[str, str]], labels: list[str]) -> float:
    f1s = []
    for lab in labels:
        tp = sum(1 for p, g in pairs if p == lab and g == lab)
        fp = sum(1 for p, g in pairs if p == lab and g != lab)
        fn = sum(1 for p, g in pairs if p != lab and g == lab)
        if tp + fp + fn == 0:
            continue  # label absent from both predictions and gold
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(f1s) / len(f1s) if f1s else 0.0


def fever_score(rec: dict[str, Any], gold: dict[str, Any]) -> bool:
    """FEVER score for one claim: the label is right AND, for SUPPORTS/REFUTES,
    the cited (page, sentence) pairs cover at least one complete gold evidence
    group. (Simplified from the official scorer, which also caps predicted
    evidence at 5 sentences; we apply the same cap. Check against the official
    implementation before reporting.)"""
    pred = mapped("fever", rec["label"])
    if pred != gold["label"]:
        return False
    if gold["label"] == "NOT ENOUGH INFO":
        return True
    cited = {(c["page_id"], c["sentence_id"]) for c in rec["citations"][:5]}
    return any(all((p, s) in cited for p, s in group) for group in gold.get("evidence", []))


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def score(runs: list[dict[str, Any]], gold_rows: list[dict[str, Any]]) -> dict[str, Any]:
    gold = {(g["dataset"], g["claim_id"]): g for g in gold_rows}
    finals = final_records(runs)
    missing = sorted({r["claim_id"] for r in finals if (r["dataset"], r["claim_id"]) not in gold})
    if missing:
        raise ValueError(f"no gold label for claims {missing}")

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    all_attempts: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in finals:
        groups[(r["dataset"], r["config_id"])].append(r)
    for r in runs:
        all_attempts[(r["dataset"], r["config_id"])].append(r)

    rows = []
    for (ds, cfg), recs in sorted(groups.items()):
        pairs = [(mapped(ds, r["label"]), gold[(ds, r["claim_id"])]["label"]) for r in recs]
        n = len(recs)
        accepted = [r for r in recs if r["status"] in ACCEPTED and r["label"]]
        attempts = all_attempts[(ds, cfg)]
        cost_all = sum(a["usage"].get("cost_usd", 0.0) for a in attempts)

        # Debate effects: compare each investigator's first-pass position to its
        # final one, against gold (H2). Only runs with positions count.
        pre_correct = post_correct = positions = harmful = helpful = 0
        for r in recs:
            g = gold[(ds, r["claim_id"])]["label"]
            for agent, first in r["first_pass_positions"].items():
                last = r["final_positions"].get(agent, first)
                ok_first, ok_last = mapped(ds, first) == g, mapped(ds, last) == g
                positions += 1
                pre_correct += ok_first
                post_correct += ok_last
                harmful += ok_first and not ok_last
                helpful += ok_last and not ok_first

        row = {
            "dataset": ds,
            "config": cfg,
            "n": n,
            "completed": sum(r["status"] == "completed" for r in recs),
            "inconclusive": sum(r["status"] == "inconclusive" for r in recs),
            "failed": sum(r["status"] in ("failed", "cancelled") for r in recs),
            "accuracy": _rate(sum(p == g for p, g in pairs), n),
            "macro_f1": round(macro_f1(pairs, LABELS[ds]), 4),
            "label_mapping_applied": sum(r["label"] == "conflicting_evidence" and ds == "fever" for r in recs),
            "citation_validity": _rate(sum(r["proposed_citations"] - r["rejected_citations"] for r in recs),
                                       sum(r["proposed_citations"] for r in recs)),
            "displayed_citations_valid": 1.0,  # by construction: only validated citations are stored (NFR-2)
            "pre_debate_position_accuracy": _rate(pre_correct, positions),
            "post_debate_position_accuracy": _rate(post_correct, positions),
            "harmful_revisions": harmful,
            "helpful_revisions": helpful,
            "fever_score": _rate(sum(fever_score(r, gold[(ds, r["claim_id"])]) for r in recs), n) if ds == "fever" else None,
            "mean_latency_s": round(sum(r["latency_seconds"] for r in recs) / n, 2),
            "mean_tokens": round(sum(r["usage"]["input_tokens"] + r["usage"]["output_tokens"] for r in recs) / n),
            "mean_searches": round(sum(r["usage"]["searches"] for r in recs) / n, 2),
            "cost_usd_total_incl_failed": round(cost_all, 4),
            "cost_per_run": round(cost_all / len(attempts), 4) if attempts else None,
            "cost_per_accepted_run": round(cost_all / len(accepted), 4) if accepted else None,
        }
        rows.append(row)

    repeats = defaultdict(list)
    for r in finals:
        repeats[(r["dataset"], r["config_id"], r["claim_id"])].append(mapped(r["dataset"], r["label"]))
    reliability = []
    for (ds, cfg, cid), labels in sorted(repeats.items()):
        if len(labels) > 1:
            reliability.append({"dataset": ds, "config": cfg, "claim_id": cid, "runs": len(labels),
                                "agreement": round(max(labels.count(x) for x in labels) / len(labels), 4)})
    return {
        "rows": rows,
        "reliability": reliability,
        "notes": [
            "Runs without a verdict (failed or inconclusive) count as wrong, never dropped.",
            "Cost includes every attempt, including failed ones that were rerun.",
            "FEVER: Conflicting Evidence maps to NOT ENOUGH INFO; label_mapping_applied counts those runs.",
            "AVeriTeC official score: not computed (stretch goal, FR-31).",
        ],
    }


def to_markdown(result: dict[str, Any]) -> str:
    cols = [("dataset", "Dataset"), ("config", "Config"), ("n", "n"), ("accuracy", "Accuracy"),
            ("macro_f1", "Macro-F1"), ("fever_score", "FEVER score"), ("citation_validity", "Citations accepted"),
            ("pre_debate_position_accuracy", "Pre-debate acc."), ("post_debate_position_accuracy", "Post-debate acc."),
            ("harmful_revisions", "Harmful rev."), ("inconclusive", "Inconcl."), ("failed", "Failed"),
            ("mean_latency_s", "Latency (s)"), ("mean_tokens", "Tokens"), ("cost_per_accepted_run", "$ / accepted run")]
    fmt = lambda v: "–" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))  # noqa: E731
    lines = ["| " + " | ".join(h for _, h in cols) + " |", "|" + "---|" * len(cols)]
    for r in result["rows"]:
        lines.append("| " + " | ".join(fmt(r[k]) for k, _ in cols) + " |")
    out = "# Benchmark results\n\nGenerated by `bench/scorer.py` from recorded runs; do not edit by hand.\n\n"
    out += "\n".join(lines) + "\n\n"
    if result["reliability"]:
        out += "## Run-to-run agreement\n\n| Dataset | Config | Claim | Runs | Agreement |\n|---|---|---|---|---|\n"
        out += "".join(f"| {r['dataset']} | {r['config']} | {r['claim_id']} | {r['runs']} | {r['agreement']:.2f} |\n" for r in result["reliability"])
        out += "\n"
    out += "## Notes\n\n" + "".join(f"- {n}\n" for n in result["notes"])
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="folder for results.json and results.md")
    ap.add_argument("--check", action="store_true", help="fail if the committed results differ from a fresh run (AC-9)")
    args = ap.parse_args(argv)

    result = score(load_jsonl(args.runs), load_jsonl(args.gold))
    js = json.dumps(result, indent=2, sort_keys=True) + "\n"
    md = to_markdown(result)
    if args.check:
        same = (args.out / "results.json").read_text() == js and (args.out / "results.md").read_text() == md
        raise SystemExit(0 if same else "committed results differ from recorded runs")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(js)
    (args.out / "results.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
