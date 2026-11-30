"""Compute tasks.csv from the cleaned traces and task_spans.csv, by the rule in method.md.

Run from this folder:  python3 times.py > tasks.csv
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import sys

CAP_MIN = 15.0  # one human gap counts at most this long (see method.md)
SUBAGENT_LOGS = {"t18": ["s2-sub1"]}  # extra logs that belong to a task


def ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(log: str) -> list[tuple[int, dict]]:
    with gzip.open(f"traces/{log}.jsonl.gz", "rt") as f:
        return [(i, json.loads(line)) for i, line in enumerate(f, 1)]


def timed(rows):
    """Message records with a timestamp; compaction summaries are skipped."""
    return [
        (i, d)
        for i, d in rows
        if d.get("type") in ("user", "assistant") and "timestamp" in d and not d.get("isCompactSummary")
    ]


def is_human(d: dict) -> bool:
    return d.get("type") == "user" and (d.get("origin") or {}).get("kind") == "human"


def ask_ids(rows) -> set[str]:
    """tool_use ids of AskUserQuestion calls: their results are the human answering."""
    out = set()
    for _, d in rows:
        if d.get("type") == "assistant":
            for x in d["message"]["content"]:
                if x.get("type") == "tool_use" and x["name"] == "AskUserQuestion":
                    out.add(x["id"])
    return out


def is_answer(d: dict, asks: set[str]) -> bool:
    c = d.get("message", {}).get("content")
    return (
        d.get("type") == "user"
        and isinstance(c, list)
        and any(x.get("type") == "tool_result" and x.get("tool_use_id") in asks for x in c)
    )


def tokens(rows, lo: int, hi: int) -> int:
    seen, total = set(), 0
    for i, d in rows:
        if lo <= i <= hi and d.get("type") == "assistant":
            m = d["message"]
            if m.get("id") in seen:
                continue
            seen.add(m.get("id"))
            u = m.get("usage") or {}
            total += sum(u.get(k, 0) or 0 for k in (
                "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return total


def main() -> None:
    spans = list(csv.DictReader(open("task_spans.csv")))
    cache: dict[str, list] = {}
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["task_id", "title", "commit", "trace", "started_at", "ended_at",
                "ai_min", "review_min", "fix_min", "tokens"])
    for s in spans:
        log = s["log"]
        rows = cache.setdefault(log, load(log))
        asks = ask_ids(rows)
        msgs = timed(rows)
        lo, hi = int(s["start_line"]), int(s["end_line"])
        fix_lines = {int(x) for x in s["fix_turns"].split()}
        fix_ranges = [tuple(map(int, r.split("-"))) for r in s["fix_ranges"].split()]
        inside = [(i, d) for i, d in msgs if lo <= i <= hi]
        ai = review = fix = 0.0
        # The opening prompt sets the first turn's kind. A task that starts mid-turn,
        # right after the previous task's commit, continues a non-fix turn.
        in_fix = is_human(inside[0][1]) and inside[0][0] in fix_lines
        for (ia, a), (ib, b) in zip(inside, inside[1:]):
            gap = max(0.0, (ts(b["timestamp"]) - ts(a["timestamp"])).total_seconds() / 60)
            if is_human(b) or is_answer(b, asks):
                review += min(gap, CAP_MIN)
                if is_human(b):
                    in_fix = ib in fix_lines
            elif in_fix or any(a0 <= ib <= b0 for a0, b0 in fix_ranges):
                fix += gap
            else:
                ai += gap
        # Reading the final answer: the gap to the next human prompt, if one follows directly.
        after = [(i, d) for i, d in msgs if i > hi]
        if after and is_human(after[0][1]):
            gap = (ts(after[0][1]["timestamp"]) - ts(inside[-1][1]["timestamp"])).total_seconds() / 60
            review += min(max(gap, 0.0), CAP_MIN)
        tok = tokens(rows, lo, hi)
        traces = [f"traces/{log}.jsonl.gz"]
        for sub in SUBAGENT_LOGS.get(s["task_id"], []):
            sub_rows = cache.setdefault(sub, load(sub))
            tok += tokens(sub_rows, 1, len(sub_rows))
            traces.append(f"traces/{sub}.jsonl.gz")
        start = ts(inside[0][1]["timestamp"]).strftime("%Y-%m-%dT%H:%M:%SZ")
        end = max(ts(d["timestamp"]) for _, d in inside).strftime("%Y-%m-%dT%H:%M:%SZ")
        w.writerow([s["task_id"], s["title"], s["commit"], " ".join(traces), start, end,
                    f"{ai:.1f}", f"{review:.1f}", f"{fix:.1f}", tok])


if __name__ == "__main__":
    main()
