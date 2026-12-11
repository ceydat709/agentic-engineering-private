"""Export the full event log of each recorded run as gzipped JSONL, so it can be committed.

    backend/.venv/bin/python -m bench.export_logs --runs runs.jsonl --db a.sqlite b.sqlite --out events.jsonl.gz

Runs whose events are in none of the databases are listed, not hidden. Event text passed through the
store's key redaction when it was written.
"""

from __future__ import annotations

import argparse
import gzip
from pathlib import Path

import bench.harness  # noqa: F401  (puts backend/ on the path)
from bench.scorer import load_jsonl


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--db", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    from rumor_mill.store import Store, make_engine

    stores = [Store(make_engine(f"sqlite:///{p}")) for p in args.db if p.exists()]
    missing, written = [], 0
    with args.out.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as f:
        for r in load_jsonl(args.runs):
            inv = r["investigation_id"]
            store = next((s for s in stores if s.get_investigation(inv)), None)
            if store is None:
                missing.append(inv)
                continue
            for e in store.events(inv):
                f.write(e.model_dump_json().encode() + b"\n")
            written += 1
    print(f"{written} run logs -> {args.out} ({args.out.stat().st_size / 1e6:.1f} MB); {len(missing)} without a log here")
    for inv in missing:
        print("  no log:", inv)


if __name__ == "__main__":
    main()
