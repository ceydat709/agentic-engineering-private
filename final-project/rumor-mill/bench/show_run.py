"""Print one recorded investigation as a readable debate transcript: first-pass
positions, debate messages, revisions, rechecks and the verdict.

    backend/.venv/bin/python -m bench.show_run --db <runs.sqlite> --id bench_averitec_59_B2_1_a1

The raw run databases (bench/runs/raw/, gitignored) hold the full event logs; the
committed runs.jsonl only has labels and citations. Useful for the analysis
examples and for choosing demo claims. Text is trimmed to --width characters.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

SHOWN = ("position_stated", "debate_message", "position_revised", "recheck_requested", "verdict_issued")


def trim(value: object, width: int) -> str:
    s = " ".join(str(value).split())
    return s if len(s) <= width else s[:width] + "…"


def transcript(db: Path, inv: str, width: int = 400) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    row = con.execute("SELECT claim, status FROM investigations WHERE id = ?", (inv,)).fetchone()
    if row is None:
        raise SystemExit(f"no investigation {inv} in {db}")
    out = [f"CLAIM: {row[0]}  (status: {row[1]})"]
    q = (f"SELECT sequence, event_type, agent_id, payload FROM events WHERE investigation_id = ? "
         f"AND event_type IN ({','.join('?' * len(SHOWN))}) ORDER BY sequence")
    for seq, et, agent, payload in con.execute(q, (inv, *SHOWN)):
        p = json.loads(payload)
        if et == "position_stated":
            pos = p["position"]
            out.append(f"[{seq}] {agent} states ({p.get('stage')}): {pos.get('label')}. {trim(pos.get('rationale', ''), width)}")
        elif et == "debate_message":
            m = p.get("message", p)
            out.append(f"[{seq}] {agent} -> {m.get('target')} (round {p.get('round', m.get('round'))}): {trim(m.get('argument', m), width)}")
        elif et == "position_revised":
            out.append(f"[{seq}] {agent} revises {p['previous']['label']} -> {p['revised']['label']}")
        elif et == "recheck_requested":
            r = p.get("request", p)
            out.append(f"[{seq}] adjudicator rechecks: {trim(r.get('reason', r), width)}")
        elif et == "verdict_issued":
            v = p["verdict"]
            out.append(f"[{seq}] VERDICT: {v.get('label')}. Uncertainty: {trim(v.get('uncertainty', ''), width)}")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, required=True, help="a runs.sqlite from bench/runs/raw/")
    ap.add_argument("--id", required=True, help="investigation ID (investigation_id in runs.jsonl)")
    ap.add_argument("--width", type=int, default=400)
    args = ap.parse_args(argv)
    print("\n".join(transcript(args.db, args.id, args.width)))


if __name__ == "__main__":
    main()
