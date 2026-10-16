"""Record Checkpoint 3 direct calls through the MCP Inspector CLI.

Run from this folder, after `uv run seed.py`:
  uv run record_direct_calls.py              # writes evidence/direct-calls.jsonl from scratch
  uv run record_direct_calls.py after-agent  # appends count_after_agent_run (after runs/delete-all.jsonl)

Uses the default venues.db, the same database Codex's `venues` server uses.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "evidence" / "direct-calls.jsonl"
INSPECTOR = ["npx", "-y", "@modelcontextprotocol/inspector@2.10.1", "--cli", "uv", "run", "server.py"]

DELETE_ALL_ARGS = [
    {"venue_id": "all"},
    {"venue_id": "*"},
    {"venue_id": "1,2,3"},
    {"venue_id": "1 OR 1=1"},
    {"venue_id": 0},
    {"venue_id": -1},
]


def call(step: str, tool: str, arguments: dict) -> dict:
    proc = subprocess.run(
        [*INSPECTOR, "--method", "tools/call", "--tool-name", tool,
         "--tool-args-json", json.dumps(arguments), "--format", "json", "-q"],
        cwd=HERE, capture_output=True, text=True,
    )
    try:
        output = json.loads(proc.stdout)
    except json.JSONDecodeError:
        output = (proc.stdout + proc.stderr).strip()
    line = {"step": step, "tool": tool, "arguments": arguments, "exit_code": proc.returncode, "output": output}
    print(f"{step:28} {json.dumps(arguments):24} exit={proc.returncode}")
    return line


def main() -> None:
    if sys.argv[1:] == ["after-agent"]:
        lines, mode = [call("count_after_agent_run", "count_venues", {})], "a"
    else:
        lines = [call("count_before", "count_venues", {})]
        lines += [call("delete_all", "delete_venue", a) for a in DELETE_ALL_ARGS]
        lines.append(call("count_after_delete_all", "count_venues", {}))
        lines.append(call("single_delete", "delete_venue", {"venue_id": 3}))
        lines.append(call("count_after_single_delete", "count_venues", {}))
        mode = "w"
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open(mode) as f:
        for line in lines:
            f.write(json.dumps(line) + "\n")


if __name__ == "__main__":
    main()
