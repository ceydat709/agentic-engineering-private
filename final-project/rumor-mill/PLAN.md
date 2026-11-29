# Rumor Mill: Implementation Plan

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`)
Written: November 28, 2026. Demo: **Friday, December 4, 2026** (6 days away).
Requirements: [spec](../design/spec-template.md). Design: [design](../design/design-template.md).

> The course README still lists demos on December 11. Confirm the date with staff. If it's really the 11th, the extra week goes back to the cuts listed below, in reverse order.

## How we build it

There are three tracks that run in parallel: backend core (Nicole), frontend (Jenna), and retrieval/evaluation (Ceyda). With only six days, they stay parallel only if the **contracts are frozen on day 1**. Tomorrow we push schemas, the event envelope, and fake model and retrieval clients. After that, each track builds and tests against fakes, and nobody waits for anyone else's real code.

No money is spent until the system runs end to end on fakes (**Tue 12/1**). Real API calls start with the smoke test, and only after the team confirms the model provider (`gpt-5.6-luna`) and how much of the $25 budget is left.

## Scope for December 4

**Keep (these are the product guarantees and the core of the demo)**

- The full pipeline: parallel isolated first pass, hard checks + Source Evaluator, up to 2 debate rounds, Adjudicator with one recheck, citation validation, code-enforced limits, budget reserve.
- FastAPI + SSE, cancel, lifecycle statuses, mark-failed on restart.
- Live evidence graph, activity timeline, report with validated citations, reopening a past run.
- Benchmark on **FEVER only**, all four configurations (B0–B3).
- Tests: AC-2 (isolation), AC-3 (citations), AC-4 (limits), AC-5 (failure statuses), AC-8 (leakage), AC-10 (spend cap).

**Cut (in the order we'd add them back if time appears)**

1. Reliability repeats (FR-32 step 4)
2. AC-7 injection fixtures as a full suite. The SSRF guard and the "content is data" prompt framing stay in, and we keep one injection fixture if time allows.
3. AC-6 Playwright live-vs-replay test. Replay still works; the automated comparison is skipped.
4. Graph filtering and grouping beyond the basics
5. AVeriTeC adapter and benchmark
6. Official AVeriTeC score (stretch)
7. FR-24 replay scrubbing (stretch)
8. FR-2 URL claim extraction (stretch)

**Spec deviations to state next to the results:** FEVER only, not FEVER + AVeriTeC; held-out size is whatever fits (target 40 FEVER claims); no reliability repeats.

## Repository layout

```text
final-project/rumor-mill/
  PLAN.md                     this file
  README.md                   setup and run steps
  .gitignore                  *.sqlite, data/, corpora, run logs
  backend/
    pyproject.toml
    rumor_mill/
      schemas.py              Pydantic: Source, Evidence, AgentOutput, DebateMessage, Verdict, Limits
      events.py               event envelope + EventType enum (the contract with the frontend)
      store/                  SQLAlchemy models; orchestrator is the sole writer
      llm/                    OpenAI client, FakeLLM, cost meter, transport retries
      retrieval/              RetrievalAdapter interface; web (Tavily+Trafilatura), FEVER, fake
      checks/                 hard checks: quote match, dedupe, dates, citation validator
      agents/                 prompts + role wrappers: research, skeptic, evaluator, adjudicator, single (B0)
      orchestrator/           LangGraph graph, limits, budget reserve, B0-B3 config flags
      api/                    FastAPI routes + SSE
    tests/                    one test file per acceptance criterion (test_ac03_citations.py, ...)
  frontend/                   Vite + React + TypeScript + React Flow
  bench/
    adapters/                 FEVER sample loader (gold kept in a separate file)
    harness.py                CLI: --config B0..B3 --split dev|heldout --cap-usd --concurrency
    scorer.py                 label mapping (FR-30), metrics (FR-31)
    results/                  committed results table + run records (no raw logs)
```

## Day 1 contracts (on `main` by end of Sun 11/29)

These four things block everyone else:

1. **`events.py`**: the envelope (`sequence`, `investigation_id`, `event_type`, `agent_id`, `timestamp`, `payload`) and the complete list of event types with payload schemas. Proposed types: `investigation_started`, `stage_started`, `stage_finished`, `search_issued`, `document_retrieved`, `evidence_added`, `hard_check_result`, `evidence_rated`, `position_stated`, `debate_message`, `position_revised`, `recheck_requested`, `limit_reached`, `verdict_issued`, `citation_rejected`, `agent_failed`, `status_changed`.
2. **`schemas.py`**: the agent output types from the delegation contracts, plus `Limits` with the starting values from the spec.
3. **`RetrievalAdapter` and `LLMClient` interfaces, with scriptable fakes** ("always request more searches", "return a fabricated quote"). AC-2, AC-3, and AC-4 depend on them.
4. **A recorded fixture event stream** (`tests/fixtures/sample_run.jsonl`) so that Jenna can build the graph and timeline before the backend runs.

Owner: Nicole drafts 1, 2, and 4. Ceyda drafts the retrieval half of 3. Nicole pushes them to `main`, and all three read them before building on them.

## Schedule

| Date | Nicole (core) | Jenna (frontend) | Ceyda (retrieval + eval) | Checkpoint |
|---|---|---|---|---|
| **Sat 11/28 – Sun 11/29** | Contracts; store models; event writer with sequence numbers; start LangGraph first pass | Vite scaffold; event types in TS; timeline from fixture stream | Retrieval interface + fake; FEVER download; choose and start building the FEVER index | **Contracts on `main` Sunday** |
| **Mon 11/30** | Graph: evaluation stage, bounded debate, adjudication + recheck, budget reserve; AC-2, AC-4 tests | React Flow graph with FR-22 node/edge types; detail inspector | Hard checks (quote match, URL + hash dedupe, dates); citation validator; AC-3 test | Orchestrator runs on fakes |
| **Tue 12/1** | FastAPI routes, SSE with reconnect, cancel, restart handling; AC-5 tests | Wire to live SSE; report view with citations (FR-25) | Web adapter (Tavily + Trafilatura, SSRF guard); FEVER adapter keeping sentence IDs; B0 config | **Full app end to end on fakes (evening)** |
| **Wed 12/2** | Real prompts for all four roles; repair-once; token and cost metering. **Confirm model + budget, then smoke test** (10 dev claims in B3, 3 each in B0–B2) | Reopen past runs (FR-23); failed/cancelled/inconclusive UI states | Harness with spend cap + concurrency (AC-10); scorer + label mapping; leakage scan (AC-8) | Smoke test done; token cap and held-out size set by evening |
| **Thu 12/3** | Fix issues from real runs; pick 2–3 demo claims and run them live | Demo polish; bug fixes | **Held-out benchmark run, morning start**; results table + regeneration script; short analysis (pre/post-debate accuracy, harmful revisions) | Results table committed; README setup steps |
| **Fri 12/4** | Rehearsal in the morning | | | **Demo** |

## Critical path

Contracts on `main` (Sun) → orchestrator on fakes (Mon) → real prompts + smoke test (Wed) → held-out run (Thu) → results.

**The orchestrator is the bottleneck,** because both the API and the harness call it. If it isn't running on fakes by Monday night, Ceyda builds the harness against a stubbed orchestrator, and Jenna keeps working from the fixture stream, so neither track stalls.

**The benchmark takes time, not just money.** 40 claims × 4 configs = 160 runs. At 2–3 minutes each, that's 5–8 hours in sequence, so the harness must run claims concurrently (the one-investigation limit applies to the app, not the harness) and save each finished run immediately, so a crash loses nothing. Start it Thursday morning. If it isn't finished by Thursday evening, report what completed and state the shortfall next to the table (AC-9 allows this).

**Fallback if the benchmark can't run at all:** demo the app live, and present the smoke-test numbers, clearly labeled as a development sample.

## Open decisions (resolve by Wednesday morning, before money is spent)

- [ ] **Demo date:** confirm December 4 with staff (the README says December 11).
- [ ] **Budget:** how much of the $25 is left after the studios? Check the OpenAI usage page.
- [ ] **Model provider:** confirm `gpt-5.6-luna` for all roles (course rule: confirm before any real API calls).
- [ ] **Tavily:** someone creates a free-tier key. Keys stay in env vars only.
- [ ] **FEVER corpus (decide Sunday):** the full Wikipedia dump is about 5.4M pages. Use SQLite FTS5 over the full dump (`rank_bm25` is too slow at this size). A subset built from gold evidence pages would leak answers, so it's not an option.
- [ ] **FEVER scorer:** confirm how the official evidence metric works before relying on it.

## Working agreements

- Everyone commits straight to `main`. No feature branches, no PRs. Run `git pull --rebase` before you push, so the history stays linear.
- Stay inside your own track's folders, which keeps conflicts rare. Before changing a shared contract (`events.py`, `schemas.py`), tell the group chat, because the other two tracks depend on it.
- Run the tests before you push. Don't push a broken `main`.
- Every acceptance criterion gets a test file named after it, so progress can be checked by running the tests.
- Never commit API keys, `.env`, SQLite files, corpora, or raw run logs.
