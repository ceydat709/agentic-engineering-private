"""Analysis of the held-out benchmark for the demo (spec H1-H3).

Reads only recorded runs and gold files, so anyone can regenerate it:

    backend/.venv/bin/python -m bench.analyze \
        --runs bench/results/heldout/runs.jsonl --gold bench/results/heldout/gold.jsonl \
        --repeats bench/results/repeats/runs.jsonl --out bench/results/heldout/analysis.md

Everything is per claim and paired: each config ran the same 20 claims per dataset.
Significance uses the exact two-sided McNemar (sign) test on discordant claims.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from typing import Any

from bench.scorer import final_records, load_jsonl, mapped

ALL_CONFIGS = ["B0", "B1", "B2", "B3", "B4", "B5"]
DEBATE_CONFIGS = {"B2", "B3", "B4", "B5"}  # configs with a debate stage
PAIRS = [("B0", "B1"), ("B1", "B2"), ("B2", "B3"), ("B1", "B3"), ("B0", "B3"), ("B3", "B4"), ("B0", "B4"),
         ("B4", "B5"), ("B3", "B5"), ("B0", "B5"),
         ("B0x3", "B3"), ("B0x3", "B4"), ("B0x3", "B5"), ("ENS", "B4")]

# Voting baselines (improvement round, rules fixed in plan/4 before the test results):
# - B0x3: the single agent run 3 independent times per claim (from --vote-runs, B0 with
#   --repeats 3); majority of the three *benchmark* labels; if all three differ, repeat 1's.
#   Failed or missing repeats are skipped; with none left the claim counts as wrong.
# - ENS: majority of the benchmark labels of B0, B3 and B4 on the same claim; if all three
#   differ, B4's.
PSEUDO = ["B0x3", "ENS"]


def majority(labels: list[str | None], fallback: str | None) -> str | None:
    votes = [x for x in labels if x is not None]
    best = max(set(votes), key=votes.count, default=None)
    return best if best is not None and votes.count(best) >= 2 else fallback
HEDGE = {"insufficient_evidence", "conflicting_evidence"}


def mcnemar_p(wins: int, losses: int) -> float:
    """Exact two-sided McNemar: binomial(n = wins + losses, 0.5)."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({n / d:.0%})" if d else "0/0"


def kind(label: str | None) -> str:
    if label is None:
        return "none"
    return "hedge" if label in HEDGE else "decisive"


def analyze(runs: list[dict], gold_rows: list[dict], repeats: list[dict] | None,
            vote_runs: list[dict] | None = None, pooled: bool = False) -> dict[str, Any]:
    gold = {(g["dataset"], g["claim_id"]): g for g in gold_rows}
    recs = [r for r in final_records(runs) if r["repeat"] == 1]
    by = {(r["dataset"], r["config_id"], r["claim_id"]): r for r in recs}
    datasets = sorted({r["dataset"] for r in recs})
    present = {r["config_id"] for r in recs}
    CONFIGS = [c for c in ALL_CONFIGS if c in present]
    DEBATE = [c for c in CONFIGS if c in DEBATE_CONFIGS]
    out: dict[str, Any] = {"datasets": {}, "configs": CONFIGS, "debate_configs": DEBATE}

    for ds in datasets:
        claims = sorted({r["claim_id"] for r in recs if r["dataset"] == ds})
        right = {(c, cid): mapped(ds, by[(ds, c, cid)]["label"]) == gold[(ds, cid)]["label"]
                 for c in CONFIGS for cid in claims if (ds, c, cid) in by}
        d: dict[str, Any] = {"n": len(claims)}
        scored = list(CONFIGS)
        if vote_runs:
            reps: dict[str, dict[int, str | None]] = defaultdict(dict)
            for r in final_records(vote_runs):
                if r["dataset"] == ds and r["config_id"] == "B0":
                    reps[r["claim_id"]][r["repeat"]] = mapped(ds, r["label"]) if r["label"] else None
            for cid in claims:
                labs = [reps[cid][k] for k in sorted(reps[cid])]
                right[("B0x3", cid)] = majority(labs, reps[cid].get(1)) == gold[(ds, cid)]["label"]
            d["vote_runs_per_claim"] = sorted({len(v) for v in reps.values()})
            d["b0x3_cost_per_claim"] = round(sum(r["usage"]["cost_usd"] for r in final_records(vote_runs)
                                                 if r["dataset"] == ds) / len(claims), 4)
            scored.append("B0x3")
        if {"B0", "B3", "B4"} <= present:
            for cid in claims:
                labs = [mapped(ds, by[(ds, c, cid)]["label"]) if by[(ds, c, cid)]["label"] else None for c in ("B0", "B3", "B4")]
                right[("ENS", cid)] = majority(labs, labs[2]) == gold[(ds, cid)]["label"]
            scored.append("ENS")
        d["scored"] = scored

        # Accuracy and paired comparisons (H3).
        d["accuracy"] = {c: sum(right[(c, cid)] for cid in claims) for c in scored}
        d["paired"] = {}
        for a, b in [(a, b) for a, b in PAIRS if a in scored and b in scored]:
            w = sum(right[(b, cid)] and not right[(a, cid)] for cid in claims)
            l_ = sum(right[(a, cid)] and not right[(b, cid)] for cid in claims)
            d["paired"][f"{a}->{b}"] = {"gains": w, "losses": l_, "p": round(mcnemar_p(w, l_), 3)}

        # Where errors come from: predicted vs gold, B0 and B3.
        d["confusion"] = {}
        for c in [c for c in ("B0", "B3", "B4") if c in present]:
            cm = Counter(f"gold {gold[(ds, cid)]['label']} -> {mapped(ds, by[(ds, c, cid)]['label'])}" for cid in claims)
            d["confusion"][c] = dict(sorted(cm.items()))

        # Debate (H2): agreement after the independent first pass, and what debate did with it.
        deb: dict[str, Any] = {}
        for c in DEBATE:
            rows = [by[(ds, c, cid)] for cid in claims]
            g = {r["claim_id"]: gold[(ds, r["claim_id"])]["label"] for r in rows}
            agree = [r for r in rows if len(set(map(lambda x: mapped(ds, x), r["first_pass_positions"].values()))) == 1]
            disagree = [r for r in rows if r not in agree]
            agree_wrong = [r for r in agree if mapped(ds, next(iter(r["first_pass_positions"].values()))) != g[r["claim_id"]]]
            converged = [r for r in disagree
                         if len({mapped(ds, x) for x in r["final_positions"].values()}) == 1]
            moves = Counter()
            for r in rows:
                for v in r["revisions"]:
                    if mapped(ds, v["from"]) == mapped(ds, v["to"]):
                        moves["same benchmark label"] += 1
                    else:
                        moves[f"{kind(v['from'])} -> {kind(v['to'])}"] += 1
            positions = harmful = helpful = 0
            harmful_cases = []
            for r in rows:
                for agent, first in r["first_pass_positions"].items():
                    last = r["final_positions"].get(agent, first)
                    ok1, ok2 = mapped(ds, first) == g[r["claim_id"]], mapped(ds, last) == g[r["claim_id"]]
                    positions += 1
                    harmful += ok1 and not ok2
                    helpful += ok2 and not ok1
                    if ok1 and not ok2:
                        harmful_cases.append({"claim_id": r["claim_id"], "agent": agent, "from": first, "to": last,
                                              "verdict": r["label"], "verdict_right": mapped(ds, r["label"]) == g[r["claim_id"]],
                                              "investigation_id": r["investigation_id"]})
            # Adjudicator: verdict that matches neither debater's final position.
            overrides = [r for r in rows if mapped(ds, r["label"]) not in {mapped(ds, x) for x in r["final_positions"].values()}]
            deb[c] = {
                "first_pass_agree": len(agree),
                "agree_but_wrong": len(agree_wrong),
                "agree_wrong_fixed": sum(mapped(ds, r["label"]) == g[r["claim_id"]] for r in agree_wrong),
                "disagree": len(disagree),
                "disagree_converged": len(converged),
                "disagree_verdict_right": sum(mapped(ds, r["label"]) == g[r["claim_id"]] for r in disagree),
                "agree_verdict_right": sum(mapped(ds, r["label"]) == g[r["claim_id"]] for r in agree),
                "runs_with_revisions": sum(bool(r["revisions"]) for r in rows),
                "revisions": sum(len(r["revisions"]) for r in rows),
                "revision_moves": dict(moves),
                "positions": positions, "helpful": helpful, "harmful": harmful,
                "harmful_cases": harmful_cases,
                "adjudicator_overrides": len(overrides),
                "overrides_right": sum(mapped(ds, r["label"]) == g[r["claim_id"]] for r in overrides),
            }
        d["debate"] = deb

        # Source Evaluator (H1): exclusions and duplicates seen by the run, B2 vs B3.
        d["evidence"] = {}
        for c in CONFIGS:
            rows = [by[(ds, c, cid)] for cid in claims]
            n_cit = [len(r["citations"]) for r in rows]
            pages = [len({x.get("page_id") or x.get("evidence_id") for x in r["citations"]}) for r in rows]
            d["evidence"][c] = {
                "evidence_total": sum(r["evidence_total"] for r in rows),
                "evidence_excluded": sum(r["evidence_excluded"] for r in rows),
                "citations": sum(n_cit),
                "mean_citations": round(sum(n_cit) / len(rows), 2),
                "cited_items_sharing_a_source": sum(n - p for n, p in zip(n_cit, pages)),
            }

        # AVeriTeC score ceiling: METEOR <= 1 per item and the score divides by the number of
        # gold QA pairs, so a run that cites k items against m gold pairs can score at most k/m.
        if ds == "averitec":
            ceil = {}
            for c in CONFIGS:
                rows = [by[(ds, c, cid)] for cid in claims]
                caps = [min(len(r["citations"]), 10) / len(gold[(ds, r["claim_id"])]["qa"]) for r in rows]
                ceil[c] = {"cannot_pass": sum(x <= 0.25 for x in caps),
                           "label_right_but_cannot_pass": sum(x <= 0.25 and right[(c, r["claim_id"])] for x, r in zip(caps, rows))}
            d["averitec_ceiling"] = ceil
            d["gold_qa_pairs_mean"] = round(sum(len(gold[(ds, cid)]["qa"]) for cid in claims) / len(claims), 2)

        # Cost and time (H3).
        d["cost"] = {}
        for c in CONFIGS:
            rows = [by[(ds, c, cid)] for cid in claims]
            d["cost"][c] = {
                "usd_per_run": round(sum(r["usage"]["cost_usd"] for r in rows) / len(rows), 4),
                "tokens_per_run": round(sum(r["usage"]["input_tokens"] + r["usage"]["output_tokens"] for r in rows) / len(rows)),
                "latency_s": round(sum(r["latency_seconds"] for r in rows) / len(rows), 1),
                "searches_per_run": round(sum(r["usage"]["searches"] for r in rows) / len(rows), 1),
            }
        out["datasets"][ds] = d

    if pooled and len(datasets) > 1:
        out["pooled"] = {}
        for key in out["datasets"][datasets[0]]["paired"]:
            if all(key in out["datasets"][ds]["paired"] for ds in datasets):
                w = sum(out["datasets"][ds]["paired"][key]["gains"] for ds in datasets)
                l_ = sum(out["datasets"][ds]["paired"][key]["losses"] for ds in datasets)
                out["pooled"][key] = {"gains": w, "losses": l_, "p": round(mcnemar_p(w, l_), 3),
                                      "n": sum(out["datasets"][ds]["n"] for ds in datasets)}
    if repeats:
        rel = defaultdict(list)
        for r in final_records(repeats):
            rel[(r["dataset"], r["config_id"], r["claim_id"])].append(mapped(r["dataset"], r["label"]))
        out["reliability"] = {
            c: {"claims": sum(1 for k in rel if k[1] == c),
                "all_runs_agree": sum(1 for k, v in rel.items() if k[1] == c and len(set(v)) == 1),
                "runs_per_claim": sorted({len(v) for k, v in rel.items() if k[1] == c})}
            for c in sorted({k[1] for k in rel})}
    return out


def to_markdown(a: dict[str, Any]) -> str:
    CONFIGS, DEBATE = a["configs"], a["debate_configs"]
    L = ["# Held-out benchmark: analysis", "",
         "Generated by `bench/analyze.py` from the recorded runs; regenerate rather than edit.", ""]
    for ds, d in a["datasets"].items():
        n = d["n"]
        L += [f"## {ds.upper()} (n = {n} claims per config)", "", "### Accuracy and paired comparisons", "",
              "| Config | Correct |", "|---|---|"]
        L += [f"| {c} | {pct(d['accuracy'][c], n)} |" for c in d.get("scored", CONFIGS)]
        L += ["", "| Change | Claims gained | Claims lost | Exact McNemar p |", "|---|---|---|---|"]
        L += [f"| {k} | {v['gains']} | {v['losses']} | {v['p']} |" for k, v in d["paired"].items()]
        L += ["", f"### Predicted vs gold ({' and '.join(d['confusion'])})", ""]
        for c, cm in d["confusion"].items():
            L += [f"**{c}**: " + "; ".join(f"{pair}: {k}" for pair, k in cm.items()), ""]
        L += ["### Debate (H2)", "", "| | " + " | ".join(DEBATE) + " |", "|---|" + "---|" * len(DEBATE)]
        rows = [("Agents agree after first pass", lambda x: pct(x["first_pass_agree"], n)),
                ("...and are wrong together", lambda x: str(x["agree_but_wrong"])),
                ("...of those, final verdict right anyway", lambda x: str(x["agree_wrong_fixed"])),
                ("Agents disagree after first pass", lambda x: pct(x["disagree"], n)),
                ("...converge during debate", lambda x: pct(x["disagree_converged"], x["disagree"])),
                ("...final verdict right", lambda x: pct(x["disagree_verdict_right"], x["disagree"])),
                ("Runs with any revision", lambda x: str(x["runs_with_revisions"])),
                ("Revisions (total)", lambda x: str(x["revisions"])),
                ("Agent positions helped / harmed", lambda x: f"{x['helpful']} / {x['harmful']} of {x['positions']}"),
                ("Adjudicator overrode both debaters", lambda x: f"{x['adjudicator_overrides']} ({x['overrides_right']} right)")]
        L += [f"| {name} | " + " | ".join(f(d["debate"][c]) for c in DEBATE) + " |" for name, f in rows]
        for c in DEBATE:
            mv = d["debate"][c]["revision_moves"]
            if mv:
                L += ["", f"{c} revision directions: " + "; ".join(f"{k}: {v}" for k, v in sorted(mv.items()))]
            for h in d["debate"][c]["harmful_cases"]:
                L += [f"- Harmful ({c}): claim {h['claim_id']}, {h['agent']} {h['from']} -> {h['to']}; "
                      f"final verdict {h['verdict']} ({'right' if h['verdict_right'] else 'wrong'}); `{h['investigation_id']}`"]
        L += ["", "### Evidence and source evaluation (H1)", "",
              "| Config | Evidence items | Excluded by checks | Citations | Citations / run | Cited items sharing a source |",
              "|---|---|---|---|---|---|"]
        L += [f"| {c} | {v['evidence_total']} | {v['evidence_excluded']} | {v['citations']} | {v['mean_citations']} | "
              f"{v['cited_items_sharing_a_source']} |" for c, v in d["evidence"].items()]
        if "averitec_ceiling" in d:
            L += ["", f"AVeriTeC score ceiling: gold has {d['gold_qa_pairs_mean']} QA pairs per claim on average, and the "
                  "score divides by that number, so a run citing k items can score at most k / (gold pairs).", "",
                  "| Config | Runs that cannot pass 0.25 whatever they cite | ...of which the label was right |", "|---|---|---|"]
            L += [f"| {c} | {pct(v['cannot_pass'], n)} | {v['label_right_but_cannot_pass']} |" for c, v in d["averitec_ceiling"].items()]
        L += ["", "### Cost and time (H3)", "", "| Config | $ / run | Tokens / run | Searches / run | Latency (s) |", "|---|---|---|---|---|"]
        L += [f"| {c} | {v['usd_per_run']:.4f} | {v['tokens_per_run']} | {v['searches_per_run']} | {v['latency_s']} |"
              for c, v in d["cost"].items()]
        if "b0x3_cost_per_claim" in d:
            L += [f"| B0x3 (3 runs, per claim) | {d['b0x3_cost_per_claim']:.4f} | | | |"]
        L += [""]
    if "pooled" in a:
        L += ["## Pooled over datasets (paired, exact McNemar)", "",
              "| Change | Claims | Gained | Lost | p |", "|---|---|---|---|---|"]
        L += [f"| {k} | {v['n']} | {v['gains']} | {v['losses']} | {v['p']} |" for k, v in a["pooled"].items()]
        L += [""]
    if "reliability" in a:
        L += ["## Run-to-run reliability", "", "| Config | Claims repeated | All repeats gave the same label |", "|---|---|---|"]
        L += [f"| {c} | {v['claims']} | {v['all_runs_agree']} |" for c, v in a["reliability"].items()]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=Path, nargs="+", required=True)
    ap.add_argument("--gold", type=Path, nargs="+", required=True)
    ap.add_argument("--repeats", type=Path)
    ap.add_argument("--vote-runs", type=Path, nargs="+", help="B0 runs with --repeats 3, for the B0x3 voting baseline")
    ap.add_argument("--pooled", action="store_true", help="add paired comparisons pooled over datasets")
    ap.add_argument("--out", type=Path, required=True, help="markdown file to write (a .json is written beside it)")
    args = ap.parse_args(argv)
    cat = lambda paths: [row for path in paths for row in load_jsonl(path)]  # noqa: E731
    a = analyze(cat(args.runs), cat(args.gold), load_jsonl(args.repeats) if args.repeats else None,
                cat(args.vote_runs) if args.vote_runs else None, pooled=args.pooled)
    md = to_markdown(a)
    args.out.write_text(md)
    args.out.with_suffix(".json").write_text(json.dumps(a, indent=2, sort_keys=True) + "\n")
    print(md)


if __name__ == "__main__":
    main()
