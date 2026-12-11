"""Freeze the dev and held-out samples (FR-32, NFR-5).

    backend/.venv/bin/python -m bench.make_samples --dev 10 --heldout 20

Reads the downloaded labelled sets (gitignored under data/):
    data/fever/shared_task_dev.jsonl        FEVER shared-task dev (labelled)
    data/averitec/dev.json                  AVeriTeC dev (labelled)
and writes, per dataset and split, two files under bench/samples/:
    <dataset>_<split>_claims.jsonl   what the harness reads: no labels, no evidence
    <dataset>_<split>_gold.jsonl     what only the scorer reads

Sampling is stratified by label (as even as each label's supply allows),
seeded, and dev and held-out never share a claim. Same inputs + same seed =
same files, so anyone can regenerate them.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = Path(__file__).resolve().parent / "samples"


def stratified(items: list[dict], label_of, sizes: dict[str, int], seed: int) -> dict[str, list[dict]]:
    """Split items into disjoint samples of the given sizes, each as evenly
    spread over labels as supply allows."""
    by_label: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_label[label_of(it)].append(it)
    rng = random.Random(seed)
    for lab in sorted(by_label):
        rng.shuffle(by_label[lab])
    pools = {lab: list(v) for lab, v in sorted(by_label.items())}
    out = {}
    for split, n in sizes.items():
        picked: list[dict] = []
        labels = sorted(pools)
        i = 0
        while len(picked) < n and any(pools[lab] for lab in labels):
            lab = labels[i % len(labels)]
            if pools[lab]:
                picked.append(pools[lab].pop())
            i += 1
        out[split] = picked
    return out


def fever(sizes: dict[str, int], seed: int) -> dict[str, tuple[list[dict], list[dict]]]:
    rows = [json.loads(line) for line in (DATA / "fever" / "shared_task_dev.jsonl").read_text().split("\n") if line.strip()]
    samples = stratified(rows, lambda r: r["label"], sizes, seed)
    out = {}
    for split, picked in samples.items():
        claims, gold = [], []
        for r in picked:
            cid = str(r["id"])
            claims.append({"claim_id": cid, "dataset": "fever", "claim": r["claim"]})
            groups = []
            for evset in r.get("evidence") or []:
                group = sorted({(e[2], e[3]) for e in evset if e[2] is not None})
                if group and [list(g) for g in group] not in groups:
                    groups.append([list(g) for g in group])
            gold.append({"claim_id": cid, "dataset": "fever", "label": r["label"], "evidence": groups})
        out[split] = (claims, gold)
    return out


def _iso(date: str | None) -> str | None:
    if not date or date == "None":
        return None
    for fmt in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def averitec_gold_qa(row: dict) -> list[list[str]]:
    """Gold evidence as [question, answer] pairs, one per answer, for the AVeriTeC
    score. Boolean answers carry their explanation, as in the official scorer."""
    out = []
    for q in row.get("questions") or []:
        for a in q.get("answers") or []:
            text = a.get("answer") or ""
            if a.get("answer_type") == "Boolean" and a.get("boolean_explanation"):
                text += ". " + a["boolean_explanation"]
            out.append([q["question"], text])
    return out


def add_averitec_qa() -> None:
    """Add gold question-answer pairs to the frozen AVeriTeC gold files in place,
    by claim ID, without resampling. Claims files are not touched."""
    rows = json.loads((DATA / "averitec" / "dev.json").read_text())
    for path in sorted(OUT.glob("averitec_*_gold.jsonl")):
        gold = [json.loads(line) for line in path.read_text().split("\n") if line.strip()]
        claims_path = path.with_name(path.name.replace("_gold", "_claims"))
        text = {c["claim_id"]: c["claim"] for c in map(json.loads, filter(str.strip, claims_path.read_text().split("\n")))}
        for g in gold:  # claim IDs are positions in dev.json: refuse a different version of the file
            if rows[int(g["claim_id"])]["claim"] != text[g["claim_id"]]:
                raise SystemExit(f"dev.json does not match the frozen samples (claim {g['claim_id']})")
        for g in gold:
            g["qa"] = averitec_gold_qa(rows[int(g["claim_id"])])
        path.write_text("".join(json.dumps(g, sort_keys=True) + "\n" for g in gold))
        print(f"{path.name}: {len(gold)} claims, {sum(len(g['qa']) for g in gold)} gold QA pairs")


def averitec(sizes: dict[str, int], seed: int, store: Path | None) -> dict[str, tuple[list[dict], list[dict]]]:
    rows = json.loads((DATA / "averitec" / "dev.json").read_text())
    for i, r in enumerate(rows):
        r["_id"] = str(i)  # AVeriTeC claim IDs are positions in the split file
    if store is not None:  # only claims whose knowledge store we actually have
        rows = [r for r in rows if (store / f"{r['_id']}.json").exists()]
    samples = stratified(rows, lambda r: r["label"], sizes, seed)
    out = {}
    for split, picked in samples.items():
        claims, gold = [], []
        for r in picked:
            claims.append({
                "claim_id": r["_id"], "dataset": "averitec", "claim": r["claim"], "claim_date": _iso(r.get("claim_date")),
                # Not gold: the fact-check article is metadata the adapter uses to keep the verdict out of reach.
                "exclude_urls": [u for u in (r.get("fact_checking_article"),) if u and u != "None"],
            })
            gold.append({"claim_id": r["_id"], "dataset": "averitec", "label": r["label"], "qa": averitec_gold_qa(r)})
        out[split] = (claims, gold)
    return out


def _rows(rows: list[dict]) -> str:
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)


def write(dataset: str, result: dict[str, tuple[list[dict], list[dict]]], only: set[str] | None = None) -> None:
    """Write the sample files. With `only`, every other split must regenerate
    byte-for-byte identical to its committed files (so a new split can be added
    without touching frozen ones), and only the splits in `only` are written."""
    OUT.mkdir(parents=True, exist_ok=True)
    if only is not None:
        for split, (claims, gold) in result.items():
            if split in only:
                continue
            for kind, rows in (("claims", claims), ("gold", gold)):
                path = OUT / f"{dataset}_{split}_{kind}.jsonl"
                if not path.exists() or path.read_text() != _rows(rows):
                    raise SystemExit(f"{path.name} would change: the data files or seed differ from the frozen samples")
    for split, (claims, gold) in result.items():
        if only is not None and split not in only:
            continue
        for kind, rows in (("claims", claims), ("gold", gold)):
            path = OUT / f"{dataset}_{split}_{kind}.jsonl"
            path.write_text(_rows(rows))
        labels = defaultdict(int)
        for g in gold:
            labels[g["label"]] += 1
        print(f"{dataset} {split}: {len(claims)} claims {dict(labels)}")


FROZEN_ORDER = ("dev", "heldout", "test", "dev2", "confirm")  # the order splits were drawn in


def frozen_sizes(dataset: str) -> dict[str, int]:
    """Sizes of the committed splits, in drawing order (absent splits are skipped)."""
    sizes = {}
    for split in FROZEN_ORDER:
        path = OUT / f"{dataset}_{split}_claims.jsonl"
        if path.exists():
            sizes[split] = sum(1 for line in path.read_text().split("\n") if line.strip())
    return sizes


def new_split(name: str, n: dict[str, int], seed: int, store: Path | None) -> None:
    """Draw a new split after every frozen split (plan/6 `confirm`, plan/7 `power`). `write`
    checks that each frozen split regenerates byte for byte, so the new claims are disjoint
    from all of them and nothing committed changes."""
    for dataset, size in n.items():
        if size <= 0:
            continue
        sizes = {**{k: v for k, v in frozen_sizes(dataset).items() if k != name}, name: size}
        result = fever(sizes, seed) if dataset == "fever" else averitec(sizes, seed, store)
        write(dataset, result, only={name})


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dev", type=int, default=10, help="dev claims per dataset (smoke test)")
    ap.add_argument("--heldout", type=int, default=20, help="held-out claims per dataset (minimum 20)")
    ap.add_argument("--dev2", type=int, default=0,
                    help="claims per dataset for an extra tuning split, drawn after the test split "
                         "(pass the same --test as when it was frozen); only dev2 files are written")
    ap.add_argument("--test", type=int, default=0,
                    help="claims per dataset for a fresh final test split, disjoint from dev and held-out. "
                         "Only the test files are written; dev and held-out must regenerate unchanged")
    ap.add_argument("--confirm", nargs=2, type=int, default=None, metavar=("FEVER", "AVERITEC"),
                    help="claims for a confirmation split (plan/6), drawn after every frozen split. Frozen "
                         "sizes are read from the committed files, which must regenerate unchanged")
    ap.add_argument("--power", type=int, default=None, metavar="FEVER",
                    help="FEVER claims for the plan/7 split, drawn after every frozen split including confirm")
    ap.add_argument("--seed", type=int, default=4995)
    ap.add_argument("--datasets", nargs="+", default=["fever", "averitec"])
    ap.add_argument("--averitec-store", type=Path, default=None,
                    help="only sample AVeriTeC claims that have a knowledge store file here")
    ap.add_argument("--add-averitec-qa", action="store_true",
                    help="only add gold QA pairs to the existing AVeriTeC gold files (no resampling)")
    args = ap.parse_args(argv)
    if args.add_averitec_qa:
        add_averitec_qa()
        return
    if args.confirm:
        new_split("confirm", dict(zip(("fever", "averitec"), args.confirm)), args.seed, args.averitec_store)
        return
    if args.power:
        new_split("power", {"fever": args.power}, args.seed, None)
        return
    sizes = {"dev": args.dev, "heldout": args.heldout}
    only = None
    if args.test:
        sizes["test"] = args.test  # drawn after dev and held-out, from what's left
        only = {"test"}
    if args.dev2:
        if not args.test:
            raise SystemExit("--dev2 needs --test with the frozen test size, so test claims are skipped")
        sizes["dev2"] = args.dev2  # drawn after test: never overlaps it
        only = {"dev2"}
    if "fever" in args.datasets:
        write("fever", fever(sizes, args.seed), only)
    if "averitec" in args.datasets:
        write("averitec", averitec(sizes, args.seed, args.averitec_store), only)


if __name__ == "__main__":
    main()
