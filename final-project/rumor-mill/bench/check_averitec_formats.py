"""Can our AVeriTeC evidence format clear the official score's evidence cutoff?

The official 2024 AVeriTeC score counts a claim only if its question+answer
Hungarian METEOR is > 0.25 (and the label is right). Gold evidence is full
questions with answers; ours would be (search query, quoted passage) or
(no question, quoted passage). This feeds the dataset's own gold answers as
"perfect" evidence in each format, so any drop comes from the question format
alone. Free, local, no model calls.

    backend/.venv/bin/python -m bench.check_averitec_formats --dev data/averitec/dev.json

Uses the same metric code as bench/scorer.py (see AVERITEC_* there).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from pathlib import Path

from bench.make_samples import averitec_gold_qa
from bench.scorer import AVERITEC_CUTOFF, hungarian_score, meteor

_STOP = frozenset("a an the of in on at to for and or is was were are be by with as from that this "
                  "it its did does do what who when where which how why has have had".split())


def as_query(question: str) -> str:
    """A search-engine style rendering of a question: keywords only."""
    return " ".join(w for w in re.findall(r"[A-Za-z0-9']+", question) if w.lower() not in _STOP)


FORMATS = {
    "gold question + gold answer (sanity check)": lambda q, a: f"{q} {a}",
    "search-style query + gold answer": lambda q, a: f"{as_query(q)} {a}",
    "no question + gold answer": lambda q, a: f" {a}",
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dev", type=Path, default=Path("data/averitec/dev.json"))
    ap.add_argument("--limit", type=int, default=None, help="only the first N claims (quick run)")
    args = ap.parse_args(argv)
    metric = meteor()
    claims = [c for c in json.loads(args.dev.read_text()) if averitec_gold_qa(c)][: args.limit]
    print(f"{len(claims)} AVeriTeC dev claims with gold evidence\n")
    print(f"{'evidence format':45s} {'mean Q+A':>9s} {'claims > 0.25':>14s}")
    for name, fmt in FORMATS.items():
        scores = []
        for c in claims:
            g = averitec_gold_qa(c)
            scores.append(hungarian_score([fmt(q, a) for q, a in g], [f"{q} {a}" for q, a in g], metric))
        above = sum(s > AVERITEC_CUTOFF for s in scores) / len(scores)
        print(f"{name:45s} {statistics.mean(scores):9.3f} {above:14.1%}")


if __name__ == "__main__":
    main()
