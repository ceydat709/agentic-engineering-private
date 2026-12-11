"""Run the research agent: python run.py --mode single|multi --task 99|93|100|all"""

import argparse
import asyncio
import sys

from common import HERE, MODEL, Trace, load_tasks


def load_runner(mode):
    # Imported lazily so each mode works before the other mode's file exists.
    try:
        if mode == "multi":
            from multi_agent import run_multi
            return run_multi
        from single_agent import run_single
        return run_single
    except ImportError as exc:
        sys.exit(f"{mode} mode is not available yet ({exc}).")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["single", "multi"], required=True)
    parser.add_argument("--task", choices=["99", "93", "100", "all"], required=True)
    args = parser.parse_args()

    tasks = load_tasks()
    task_ids = list(tasks) if args.task == "all" else [args.task]
    run = load_runner(args.mode)

    for task_id in task_ids:
        trace = Trace(task_id, args.mode)
        print(f"[{args.mode}] task {task_id}: running with {MODEL} ...", flush=True)
        report = await run(tasks[task_id], trace)
        report_path = HERE / "reports" / args.mode / f"{task_id}.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report.strip() + "\n", encoding="utf-8")
        trace.save(HERE / "traces" / args.mode / f"{task_id}.json")
        print(f"[{args.mode}] task {task_id}: {len(report.split())} words, {trace.search_calls} searches, "
              f"{trace.usage['input_tokens']} in / {trace.usage['output_tokens']} out tokens", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
