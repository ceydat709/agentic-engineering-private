"""Benchmark harness: run claims x configs x repeats through the same
orchestrator the app uses, and save one record per finished run.

    backend/.venv/bin/python -m bench.harness \
        --claims bench/samples/heldout_claims.jsonl --configs B0 B1 B2 B3 \
        --split heldout --retrieval fever --llm openai --cap-usd 13 \
        --concurrency 4 --out bench/runs/heldout

Guarantees:
- Gold labels are never read here. The claims file has no labels; gold lives
  in a separate file that only bench/scorer.py opens (FR-29, AC-8).
- Benchmark runs never use live search: live adapters are refused (FR-28).
- Each finished run is appended to runs.jsonl immediately, so a crash loses
  at most the runs in flight. Rerunning the same command resumes: finished
  jobs are skipped, interrupted or failed ones rerun from scratch, and their
  earlier cost still counts toward the cap (FR-20, NFR-1).
- No run starts after the cap is reached; a run in flight when the cap is
  hit stops at its next model call and is recorded as failed (AC-10).
  Runs in flight can each finish one call after the stop line, so the
  harness stops `safety_margin_usd` below the cap; recorded spend stays
  under the cap as long as one call per concurrent run costs less than that.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from rumor_mill.agents.prompts import PROMPT_VERSIONS  # noqa: E402
from rumor_mill.events import EventType  # noqa: E402
from rumor_mill.llm import CostMeter, LLMClient, Prices  # noqa: E402
from rumor_mill.orchestrator import run_investigation  # noqa: E402
from rumor_mill.orchestrator.investigator import spanned_sentences  # noqa: E402
from rumor_mill.retrieval import RetrievalAdapter  # noqa: E402
from rumor_mill.schemas import ConfigId, InvestigationStatus, RunConfig  # noqa: E402
from rumor_mill.store import Store, make_engine  # noqa: E402

ACCEPTED = {InvestigationStatus.COMPLETED, InvestigationStatus.INCONCLUSIVE}  # finished; not rerun


@dataclass(frozen=True)
class Claim:
    claim_id: str
    dataset: str
    claim: str
    claim_date: str | None = None  # ISO date
    exclude_urls: tuple[str, ...] = ()  # e.g. the claim's own fact-check article (AVeriTeC)

    @property
    def date(self) -> datetime | None:
        if not self.claim_date:
            return None
        d = datetime.fromisoformat(self.claim_date)
        return d if d.tzinfo else d.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Job:
    claim: Claim
    config_id: ConfigId
    repeat: int

    @property
    def key(self) -> str:
        return f"{self.claim.dataset}:{self.claim.claim_id}:{self.config_id}:{self.repeat}"


def load_claims(path: Path) -> list[Claim]:
    claims = []
    for line in path.read_text().split("\n"):
        if not line.strip():
            continue
        d = json.loads(line)
        leaked = {"label", "gold", "evidence", "verdict"} & set(d)
        if leaked:
            raise ValueError(f"claims file must not contain gold fields {leaked} (claim {d.get('claim_id')})")
        claims.append(Claim(str(d["claim_id"]), d["dataset"], d["claim"], d.get("claim_date"),
                            tuple(d.get("exclude_urls") or ())))
    return claims


def load_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().split("\n") if line.strip()]


def _run_record(store: Store, inv_id: str, job: Job, run_config: RunConfig, retrieval: RetrievalAdapter,
                status: str, reason: str | None, usage: dict, latency: float, attempt: int, split: str) -> dict:
    events = store.events(inv_id) if store.get_investigation(inv_id) else []
    first_pass: dict[str, str] = {}
    final: dict[str, str] = {}
    revisions: list[dict[str, Any]] = []
    rejected = 0
    verdict = None
    # Which search query found each source, per agent (for the AVeriTeC evidence
    # score: question = the query, answer = the quote). An agent can only open
    # results from its own searches, and a later search replaces earlier results.
    query_for_result: dict[tuple[str, str], str] = {}
    query_for_source: dict[tuple[str, str], str] = {}
    for e in events:
        if e.event_type == EventType.SEARCH_ISSUED:
            for hit in e.payload["hits"]:
                query_for_result[(str(e.agent_id), hit["result_id"])] = e.payload["query"]
        elif e.event_type == EventType.DOCUMENT_RETRIEVED:
            q = query_for_result.get((str(e.agent_id), e.payload["result_id"]))
            if q is not None:
                query_for_source.setdefault((str(e.agent_id), e.payload["source"]["id"]), q)
                query_for_source.setdefault(("", e.payload["source"]["id"]), q)
        if e.event_type == EventType.POSITION_STATED and e.payload["stage"] == "first_pass":
            first_pass[e.agent_id] = final[e.agent_id] = e.payload["position"]["label"]
        elif e.event_type == EventType.POSITION_REVISED:
            revisions.append({"agent": e.agent_id, "round": e.payload.get("round"),
                              "from": e.payload["previous"]["label"], "to": e.payload["revised"]["label"]})
            final[e.agent_id] = e.payload["revised"]["label"]
        elif e.event_type == EventType.CITATION_REJECTED:
            rejected += 1
        elif e.event_type == EventType.VERDICT_ISSUED:
            verdict = e.payload["verdict"]

    cited = []
    if verdict:
        for ev_id in verdict["citations"]:
            ev = store.get_evidence(inv_id, ev_id)
            src = ev and store.get_source(inv_id, ev.source_id)
            if ev is None:
                continue
            cited.append({
                "evidence_id": ev_id,
                "page_id": ev.location.page_id or (src and src[0].benchmark_doc_id),
                "sentence_id": ev.location.sentence_id,
                # All sentences the quote covers (a quote can cross a line break).
                "sentence_ids": spanned_sentences(src[1], ev.location) if src else
                ([] if ev.location.sentence_id is None else [ev.location.sentence_id]),
                "stance": ev.stance,
                "quote": ev.quote,
                "note": ev.note,  # B4 (v3 prompts): the verification question this passage answers
                "query": query_for_source.get((str(ev.retrieved_by), ev.source_id),
                                              query_for_source.get(("", ev.source_id))),
            })
    evidence = store.list_evidence(inv_id) if events else []
    return {
        "key": job.key,
        "investigation_id": inv_id,
        "claim_id": job.claim.claim_id,
        "dataset": job.claim.dataset,
        "split": split,
        "config_id": str(job.config_id),
        "repeat": job.repeat,
        "attempt": attempt,
        "status": status,
        "reason": reason,
        "label": verdict and verdict["label"],  # Rumor Mill label; scorer maps it (FR-30)
        "citations": cited,
        "proposed_citations": len(cited) + rejected,
        "rejected_citations": rejected,
        "evidence_total": len(evidence),
        "evidence_excluded": sum(1 for e in evidence if not e.eligible),
        "first_pass_positions": first_pass,
        "final_positions": final,
        "revisions": revisions,
        "usage": usage,
        "latency_seconds": round(latency, 3),
        "model": run_config.model,
        "prompt_version": run_config.prompt_version,
        "retrieval": {"adapter": retrieval.name, "limits": run_config.limits.model_dump()},
        "seed": run_config.seed,
        "finished_at": datetime.now(UTC).isoformat(),
    }


async def run_benchmark(
    claims: list[Claim],
    configs: list[ConfigId],
    *,
    out_dir: Path,
    llm_factory: Callable[[], LLMClient],
    retrieval_factory: Callable[[Claim], RetrievalAdapter],
    prices: Prices,
    cap_usd: float | None,
    split: str,
    repeats: int = 1,
    concurrency: int = 4,
    model: str = "gpt-5.6-luna",
    seed: int | None = None,
    safety_margin_usd: float = 0.25,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    runs_path = out_dir / "runs.jsonl"
    store = Store(make_engine(f"sqlite:///{out_dir / 'runs.sqlite'}"))
    store.fail_unfinished("harness restarted during run")

    previous = load_records(runs_path)
    stop_at = None if cap_usd is None else max(0.0, cap_usd - safety_margin_usd)
    meter = CostMeter(prices, stop_at)
    meter.spent_usd = sum(r["usage"].get("cost_usd", 0.0) for r in previous)  # earlier attempts still count
    done = {r["key"] for r in previous if r["status"] in ACCEPTED}
    attempts: dict[str, int] = {}
    for r in previous:
        attempts[r["key"]] = max(attempts.get(r["key"], 0), r["attempt"])

    jobs = [Job(c, cfg, rep) for rep in range(1, repeats + 1) for c in claims for cfg in configs]
    todo = [j for j in jobs if j.key not in done]
    log(f"{len(jobs)} jobs, {len(jobs) - len(todo)} already finished, {len(todo)} to run; "
        f"spent so far ${meter.spent_usd:.4f}" + (f" of ${cap_usd:.2f}" if cap_usd else ""))

    sem = asyncio.Semaphore(concurrency)
    write_lock = asyncio.Lock()
    stopped_at_cap = 0

    async def one(job: Job) -> None:
        nonlocal stopped_at_cap
        async with sem:
            if meter.exhausted:
                stopped_at_cap += 1
                return
            retrieval = retrieval_factory(job.claim)
            if getattr(retrieval, "live", False):
                raise RuntimeError("benchmark runs must not use live retrieval (FR-28)")
            run_config = RunConfig(config_id=job.config_id, model=model, prompt_version=PROMPT_VERSIONS[job.config_id], seed=seed)
            attempt = attempts.get(job.key, 0) + 1
            inv_id = f"bench_{job.key.replace(':', '_')}_a{attempt}"
            t0 = time.monotonic()
            res = await run_investigation(
                job.claim.claim, run_config, retrieval, llm_factory(), store,
                investigation_id=inv_id, cost_meter=meter, claim_id=job.claim.claim_id,
                claim_date=job.claim.date,
            )
            # The run's own usage (charged call by call through the shared meter);
            # not a before/after meter difference, which would include concurrent runs.
            usage = res.usage.model_dump()
            rec = _run_record(store, inv_id, job, run_config, retrieval, res.status, res.reason,
                              usage, time.monotonic() - t0, attempt, split)
            async with write_lock:
                with runs_path.open("a") as f:
                    f.write(json.dumps(rec, sort_keys=True) + "\n")
            log(f"  {job.key:40s} {res.status:12s} {rec['label'] or '-':22s} ${usage['cost_usd']:.4f}")

    await asyncio.gather(*(one(j) for j in todo))
    records = load_records(runs_path)
    summary = {
        "jobs": len(jobs),
        "finished": len({r["key"] for r in records if r["status"] in ACCEPTED}),
        "not_started_cap_reached": stopped_at_cap,
        "spent_usd": round(meter.spent_usd, 6),
        "cap_usd": cap_usd,
        "stopped_starting_at_usd": stop_at,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    log(json.dumps(summary))
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _retrieval_factory(kind: str) -> Callable[[Claim], RetrievalAdapter]:
    if kind == "fake":
        from rumor_mill.devfakes import default_corpus

        return lambda claim: default_corpus()
    if kind == "fever":
        from rumor_mill.retrieval.fever import FeverRetrieval  # Part 3 (Ceyda)

        shared = FeverRetrieval()
        return lambda claim: shared
    if kind == "averitec":
        from rumor_mill.retrieval.averitec import AveritecRetrieval  # Part 3 (Ceyda)

        return lambda claim: AveritecRetrieval(claim.claim_id, exclude_urls=claim.exclude_urls)
    raise SystemExit(f"unknown retrieval {kind!r}; benchmark runs never use 'web'")


def _llm_factory(kind: str, model: str) -> Callable[[], LLMClient]:
    if kind == "fake":
        from rumor_mill.devfakes import default_llm

        return lambda: default_llm()
    if kind == "openai":
        from rumor_mill.llm.openai_client import OpenAIClient

        shared = OpenAIClient(model=model)
        return lambda: shared
    raise SystemExit(f"unknown llm {kind!r}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claims", type=Path, required=True, help="JSONL of {claim_id, dataset, claim[, claim_date]}; no labels")
    ap.add_argument("--configs", nargs="+", default=["B0", "B1", "B2", "B3"], choices=[c.value for c in ConfigId])
    ap.add_argument("--split", required=True, choices=["dev", "heldout", "test", "confirm", "power"])
    ap.add_argument("--retrieval", default="fake", choices=["fake", "fever", "averitec"])
    ap.add_argument("--llm", default="fake", choices=["fake", "openai"])
    ap.add_argument("--model", default="gpt-5.6-luna")
    ap.add_argument("--out", type=Path, required=True, help="output folder (runs.jsonl, runs.sqlite, summary.json)")
    ap.add_argument("--cap-usd", type=float, default=None, help="stop starting runs once this much is spent")
    ap.add_argument("--price-in", type=float, default=None, help="USD per million input tokens (or RUMOR_MILL_PRICE_INPUT_PER_MTOK)")
    ap.add_argument("--price-out", type=float, default=None, help="USD per million output tokens (or RUMOR_MILL_PRICE_OUTPUT_PER_MTOK)")
    ap.add_argument("--repeats", type=int, default=1, help="runs per claim and config (reliability repeats)")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--safety-margin-usd", type=float, default=0.25,
                    help="stop starting work this far below the cap, so in-flight calls can't push spend over it")
    args = ap.parse_args(argv)

    if args.llm == "fake":
        prices = Prices(0.0, 0.0)
    elif args.price_in is not None and args.price_out is not None:
        prices = Prices(args.price_in, args.price_out)
    else:
        prices = Prices.from_env()
    if args.llm == "openai" and args.cap_usd is None:
        raise SystemExit("--cap-usd is required for real model runs")

    asyncio.run(run_benchmark(
        load_claims(args.claims), [ConfigId(c) for c in args.configs],
        out_dir=args.out, llm_factory=_llm_factory(args.llm, args.model),
        retrieval_factory=_retrieval_factory(args.retrieval), prices=prices, cap_usd=args.cap_usd,
        split=args.split, repeats=args.repeats, concurrency=args.concurrency, model=args.model, seed=args.seed,
        safety_margin_usd=args.safety_margin_usd,
    ))


if __name__ == "__main__":
    main()
