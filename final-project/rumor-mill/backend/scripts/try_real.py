"""One real investigation with the real model, to check the plumbing.

    cd backend && .venv/bin/python scripts/try_real.py [--web] ["claim text"]

Reads OPENAI_API_KEY (and TAVILY_API_KEY for --web) from the environment or
from backend/.env (gitignored). Uses a throwaway SQLite file under
backend/data/ (gitignored). Without --web it searches the tiny fake corpus,
so only the model path is exercised.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from rumor_mill.events import EventType  # noqa: E402
from rumor_mill.llm.openai_client import OpenAIClient  # noqa: E402
from rumor_mill.orchestrator import run_investigation  # noqa: E402
from rumor_mill.schemas import RunConfig  # noqa: E402
from rumor_mill.store import Store, make_engine  # noqa: E402


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("claim", nargs="?", default="The Great Wall of China is visible from space with the naked eye.")
    ap.add_argument("--web", action="store_true")
    ap.add_argument("--config", default="B3")
    args = ap.parse_args()

    load_dotenv(HERE / ".env")
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set (put it in backend/.env)")
    if args.web:
        from rumor_mill.retrieval.web import WebRetrieval

        retrieval = WebRetrieval()
    else:
        from rumor_mill.devfakes import default_corpus

        retrieval = default_corpus()

    (HERE / "data").mkdir(exist_ok=True)
    store = Store(make_engine(f"sqlite:///{HERE / 'data' / 'try_real.sqlite'}"))
    llm = OpenAIClient(model=os.environ.get("RUMOR_MILL_MODEL", "gpt-5.6-luna"))
    t0 = time.time()
    res = await run_investigation(args.claim, RunConfig(config_id=args.config), retrieval, llm, store)
    dt = time.time() - t0

    events = store.events(res.investigation_id)
    print(f"\ninvestigation {res.investigation_id}: {res.status} ({res.reason}) in {dt:.0f}s")
    print("events:", dict(Counter(e.event_type.value for e in events)))
    for e in events:
        if e.event_type in (EventType.AGENT_FAILED, EventType.LIMIT_REACHED, EventType.CITATION_REJECTED):
            print("  ", e.agent_id.value, e.event_type.value, e.payload)
        if e.event_type == EventType.STAGE_FINISHED:
            print("  stage", e.payload["stage"], e.payload.get("round") or "", "->", e.payload["reason"])
    if res.verdict:
        print("verdict:", res.verdict.label.value, "citations:", res.verdict.citations)
        print("uncertainty:", res.verdict.uncertainty)
    ev = store.list_evidence(res.investigation_id)
    print(f"evidence: {len(ev)} total, {sum(e.eligible for e in ev)} eligible")
    for e in ev:
        print(f"   {e.id} {e.retrieved_by.value:8s} {e.stance.value:8s} eligible={e.eligible} {e.quote[:90]!r}")
    u = res.usage
    print(f"model calls: {len(llm.calls)}  tokens in={u.input_tokens:,} out={u.output_tokens:,}")


if __name__ == "__main__":
    asyncio.run(main())
