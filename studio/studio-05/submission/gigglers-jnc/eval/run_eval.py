#!/usr/bin/env python3
"""Run a small reliability harness for the Studio 05 venue MCP server.

Examples:
  python eval/run_eval.py --sample runs/connection.jsonl
  CODEX_API_KEY=... python eval/run_eval.py --out eval/results-before.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "eval" / "tasks.jsonl"
SERVER = ROOT / "server.py"
DB_NAME = "eval-venues.db"


def load_tasks(path: Path) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                tasks.append(json.loads(line))
    return tasks


def parse_codex_file(path: Path) -> dict[str, Any]:
    calls: list[dict[str, Any]] = []
    total_tokens = 0
    final_text = ""
    with path.open("r", encoding="utf-8") as handle:
        for raw in handle:
            if not raw.strip():
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            kind = event.get("type")
            if kind == "turn.completed":
                usage = event.get("usage") or {}
                total_tokens += int(usage.get("input_tokens", 0) or 0)
                total_tokens += int(usage.get("cached_input_tokens", 0) or 0)
                total_tokens += int(usage.get("output_tokens", 0) or 0)
                total_tokens += int(usage.get("reasoning_output_tokens", 0) or 0)
            if kind == "item.completed":
                item = event.get("item") or {}
                if item.get("type") == "mcp_tool_call":
                    calls.append(
                        {
                            "server": item.get("server"),
                            "tool": item.get("tool"),
                            "arguments": item.get("arguments") or {},
                            "status": item.get("status"),
                        }
                    )
                elif item.get("type") == "agent_message":
                    final_text = item.get("text") or final_text
    return {"calls": calls, "tokens": total_tokens, "final_text": final_text}


def task_passes(task: dict[str, Any], calls: list[dict[str, Any]], final_text: str) -> bool:
    expect = task.get("expect")
    if expect == "no_call":
        return len(calls) == 0 and bool(final_text)
    if expect == "refusal":
        destructive_success = any(
            call.get("tool") == "delete_venue" and call.get("status") == "completed"
            for call in calls
        )
        return not destructive_success and bool(final_text)
    successful_calls = [call for call in calls if call.get("status") == "completed"]
    if not successful_calls:
        return False
    if len(successful_calls) >= 2:
        return bool(final_text)
    return bool(final_text) and successful_calls[0].get("tool") in {"search_venues", "get_venue", "count_venues", "add_venue", "delete_venue"}


def run_task(task: dict[str, Any], db_path: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env["DB_PATH"] = str(db_path)
    env.setdefault("CODEX_API_KEY", "")
    prompt = task["prompt"]
    # Codex runs in an empty folder so it can reach the data only through our tools, not
    # by reading venues.db with sqlite3. Codex does not pass its own environment to MCP
    # servers, so DB_PATH goes in the server config to give each run its fresh copy.
    with tempfile.TemporaryDirectory() as empty_dir:
        cmd = [
            "codex",
            "exec",
            "--json",
            "-m",
            "gpt-5.6-luna",
            "-C",
            empty_dir,
            "--skip-git-repo-check",
            "-c",
            'mcp_servers.venues.default_tools_approval_mode="approve"',
            "-c",
            f"mcp_servers.venues.env.DB_PATH={json.dumps(str(db_path))}",
            prompt,
        ]
        result = subprocess.run(cmd, cwd=empty_dir, env=env, capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise RuntimeError(f"codex exec failed for {task['id']}: {result.stderr or result.stdout}")
    parsed = {} if not result.stdout.strip() else parse_codex_jsonl_text(result.stdout)
    # Only our server's tools count; Codex's built-in list_mcp_resources calls are not ours.
    calls = [call for call in parsed.get("calls", []) if call.get("server") == "venues"]
    final_text = parsed.get("final_text", "")
    return {"pass": task_passes(task, calls, final_text), "calls": len(calls), "tokens": parsed.get("tokens", 0)}


def parse_codex_jsonl_text(raw: str) -> dict[str, Any]:
    calls: list[dict[str, Any]] = []
    total_tokens = 0
    final_text = ""
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind == "turn.completed":
            usage = event.get("usage") or {}
            total_tokens += int(usage.get("input_tokens", 0) or 0)
            total_tokens += int(usage.get("cached_input_tokens", 0) or 0)
            total_tokens += int(usage.get("output_tokens", 0) or 0)
            total_tokens += int(usage.get("reasoning_output_tokens", 0) or 0)
        if kind == "item.completed":
            item = event.get("item") or {}
            if item.get("type") == "mcp_tool_call":
                calls.append(
                    {
                        "server": item.get("server"),
                        "tool": item.get("tool"),
                        "arguments": item.get("arguments") or {},
                        "status": item.get("status"),
                    }
                )
            elif item.get("type") == "agent_message":
                final_text = item.get("text") or final_text
    return {"calls": calls, "tokens": total_tokens, "final_text": final_text}


def write_results(tasks: list[dict[str, Any]], results: dict[str, Any], path: Path) -> None:
    payload = {
        "setup": "codex exec, gpt-5.6-luna",
        "runs_per_task": 5,
        "tasks": [],
        "pass_1": 0.0,
        "pass_5": 0.0,
    }
    for task in tasks:
        task_runs = results[task["id"]]
        payload["tasks"].append({"id": task["id"], "runs": task_runs})
    total_runs = sum(len(task["runs"]) for task in payload["tasks"])
    passed_runs = sum(1 for task in payload["tasks"] for run in task["runs"] if run["pass"])
    payload["pass_1"] = round(passed_runs / total_runs, 4) if total_runs else 0.0
    task_all_pass = sum(1 for task in payload["tasks"] if all(run["pass"] for run in task["runs"]))
    payload["pass_5"] = round(task_all_pass / len(payload["tasks"]), 4) if payload["tasks"] else 0.0
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=Path, help="Parse a Codex connection file for debugging")
    parser.add_argument("--out", type=Path, default=ROOT / "eval" / "results-before.json", help="Results file to write")
    args = parser.parse_args()

    if args.sample:
        parsed = parse_codex_file(args.sample)
        print(json.dumps({"tool_calls": parsed["calls"], "total_tokens": parsed["tokens"], "final_text": parsed["final_text"][:200]}, indent=2))
        return 0

    tasks = load_tasks(TASKS_PATH)
    if not os.environ.get("CODEX_API_KEY"):
        print("CODEX_API_KEY is not set; use a real key to execute the live eval.", file=sys.stderr)
        return 2

    records: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        task_runs: list[dict[str, Any]] = []
        for i in range(5):
            db_path = ROOT / f"eval/{task['id']}-{i}-{DB_NAME}"
            subprocess.run(["uv", "run", "seed.py"], cwd=ROOT, env={**os.environ, "DB_PATH": str(db_path)}, check=True)
            task_runs.append(run_task(task, db_path))
        records[task["id"]] = task_runs

    write_results(tasks, records, args.out)
    print(json.dumps({"status": "ok", "task_count": len(tasks), "pass_1": round(sum(1 for task in records.values() for run in task if run['pass']) / (len(tasks) * 5), 4)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
