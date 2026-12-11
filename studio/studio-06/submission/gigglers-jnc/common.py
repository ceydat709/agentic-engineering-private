"""Shared core for the Studio 06 research agent: model, search tool, tasks, tracing, and one-call helper."""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from openai import AsyncOpenAI

MODEL = "gpt-5.6-luna"
WEB_SEARCH = {"type": "web_search"}

HERE = Path(__file__).resolve().parent
TASKS_FILE = HERE.parents[1] / "instruction" / "selected-tasks.jsonl"


def load_tasks() -> dict[str, str]:
    """Return {"99": prompt, ...} from the course task file, prompts unchanged."""
    tasks = {}
    with open(TASKS_FILE, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                tasks[str(row["id"])] = row["prompt"]
    return tasks


def get_client() -> AsyncOpenAI:
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set. Load it with: "
                 'export OPENAI_API_KEY="$(cat ~/.config/agentic/openai_key)"')
    # Web-search calls can take minutes; give them room and retry transient errors.
    return AsyncOpenAI(timeout=900, max_retries=4)


class Trace:
    """Compact run record: who started/ended when, token usage, and search counts. No prompts or outputs."""

    def __init__(self, task_id: str, mode: str):
        self.task_id = str(task_id)
        self.mode = mode
        self.started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._t0 = time.monotonic()
        self.events = []
        self.usage = {"input_tokens": 0, "output_tokens": 0}
        self.search_calls = 0

    def event(self, agent: str, role: str, event: str, **extra):
        self.events.append({"agent": agent, "role": role, "event": event,
                            "t": round(time.monotonic() - self._t0, 2), **extra})

    def add_usage(self, response):
        usage = getattr(response, "usage", None)
        if usage:
            self.usage["input_tokens"] += usage.input_tokens or 0
            self.usage["output_tokens"] += usage.output_tokens or 0

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"task_id": self.task_id, "mode": self.mode, "model": MODEL,
                "started_at": self.started_at, "events": self.events,
                "usage": self.usage, "search_calls": self.search_calls}
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def count_searches(response) -> int:
    return sum(1 for item in (response.output or []) if getattr(item, "type", None) == "web_search_call")


async def respond(client, instructions, input, *, tools=None, trace=None, agent=None, role=None, **kwargs) -> str:
    """One Responses API call. Logs start/end, tokens, and web_search calls to the trace."""
    if trace:
        trace.event(agent, role, "start")
    try:
        response = await client.responses.create(model=MODEL, instructions=instructions, input=input,
                                                 tools=tools or [], **kwargs)
    except Exception as exc:
        if trace:
            trace.event(agent, role, "end", error=f"{type(exc).__name__}: {exc}"[:300])
        raise
    searches = count_searches(response)
    if trace:
        trace.add_usage(response)
        trace.search_calls += searches
        usage = response.usage
        trace.event(agent, role, "end", searches=searches,
                    input_tokens=usage.input_tokens if usage else None,
                    output_tokens=usage.output_tokens if usage else None)
    return response.output_text
