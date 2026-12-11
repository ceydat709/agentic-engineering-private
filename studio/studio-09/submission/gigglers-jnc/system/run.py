"""Accept a Harbor question and run the Studio 06 multi-agent workflow."""
import argparse
import asyncio
import json
import os
import time
from pathlib import Path

async def run(args):
    # Set before importing: planner, researchers, and writer share this model.
    os.environ["STUDIO09_MODEL"] = args.model.removeprefix("openai/")
    from common import Trace
    from multi_agent import run_multi
    started = time.monotonic()
    trace = Trace("harbor", "multi")
    report = await run_multi(args.question, trace)
    if not report or not report.strip():
        raise RuntimeError("Studio 06 returned an empty answer")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report.strip() + "\n", encoding="utf-8")
    args.usage_output.parent.mkdir(parents=True, exist_ok=True)
    args.usage_output.write_text(json.dumps({
        "model": os.environ["STUDIO09_MODEL"], "openai": trace.usage,
        "search_calls": trace.search_calls,
        "wall_time_seconds": round(time.monotonic() - started, 3),
    }, indent=2) + "\n", encoding="utf-8")
    # The old trace lacks tool inputs/results; do not misrepresent it as the
    # kit's optional trace.jsonl. Tool efficiency remains unscored.

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, default=Path("/app/answer.md"))
    parser.add_argument("--usage-output", type=Path, default=Path("/app/usage.json"))
    args = parser.parse_args()
    if not args.question.strip() or not args.model.strip():
        parser.error("question and model must be nonempty")
    asyncio.run(run(args))

if __name__ == "__main__":
    main()
