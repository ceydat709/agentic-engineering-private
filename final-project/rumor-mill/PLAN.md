# Rumor Mill: Implementation Plan

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`)
Written: November 28, 2026. Demo: **Friday, December 4, 2026** (optional presentation to Google).
Requirements: [spec](../design/spec-template.md). Design: [design](../design/design-template.md).

## Status (Thu 12/3)

**FEVER test half and FEVER control eval done** (Nicole, Dec 3, about $4.84; all jobs finished, none failed).

Final test benchmark (FEVER, 50 claims): B0 68%, B3 68%, B4 70%, B0x3 66%, ENS 70%; no difference significant.
Pooled over both datasets (100 claims): B0 → B3 13 gained, 8 lost (p = 0.38); B3 → B4 3 / 3 (p = 1.0).
See `bench/results/test/fever/analysis.md` and `bench/results/test/analysis_pooled.md`.

Control-plane evaluation (FEVER): auto-accepted claims 30 / 37 right (81%) vs Rumor Mill alone 35 / 50 (70%)
and the SDK worker alone 36 / 50 (72%, at $0.0014 per claim); pass^3 over 20 claims: Rumor Mill 0.70,
never-wrong-on-its-own 0.85. See `bench/results/control/fever/`.

**Multi-agent vs single agent, powered (plan/7), pre-registered then run on 350 fresh FEVER claims ($10.07, own
key): supported.** B4 268 / 350 (77%) vs B0 255 (73%) vs Agents SDK agent 243 (69%); B4 vs SDK p = 0.0008, B4 vs
B0 p = 0.043 (Holm). H2 is marginal (see plan/7).

**Trust-signal confirmation (plan/6), pre-registered then run on 120 fresh claims ($3.50): not supported.**
Rumor Mill right on 64% of auto-accepted claims vs 69% of escalated ones (p = 0.91); the exploratory gap on the
test split did not replicate. No rule we tried beats Rumor Mill alone without a person.

**Demo claims chosen and run live** (B3, web search): Great Wall → Refuted, octopus three hearts → Supported,
"humans have five senses" → Conflicting evidence. Details and caveats in [plan/1](plan/1-core-nicole.md) "Thu 12/3".

Dec 3 fixes (Ceyda): API keys redacted from stored and streamed errors; app runs record their cost; a
race when two processes open a new database at once (the occasional AC-5 test failure). 172 backend tests.

**Left:** reflections (Nicole; Ceyda rewrites her draft), AC-11 with real keys,
rehearsal (demo Fri 12/4), slides with the FEVER numbers.

## Status (Wed 12/2)

**Control plane (L4) built** to meet the final-project brief: two worker kinds (Rumor Mill B4 and an OpenAI
Agents SDK agent), persistent queue and dispatch, start / watch / kill / resume with crash recovery, a code
verification gate at fan-in, a cost ledger with a budget stop, and a human review queue, in the CLI, the API and
the app's **Two-worker check** page. Part 5: [plan/5-control-plane.md](plan/5-control-plane.md). Rubric map:
[docs/RUBRIC.md](docs/RUBRIC.md); also [CONTROL_PLANE](docs/CONTROL_PLANE.md),
[BOUNDARY_OF_TRUST](docs/BOUNDARY_OF_TRUST.md), [EPISODE_RECORD](docs/EPISODE_RECORD.md),
[RESULTS_AND_LIMITS](docs/RESULTS_AND_LIMITS.md).

Final test benchmark (AVeriTeC, 50 claims): B0 44%, B3 54%, B4 52%, B0x3 46%, ENS 52%; no difference
significant. FEVER test half still to run on the FEVER-index machine.

Control-plane evaluation (AVeriTeC): auto-accepted claims 17 / 30 right (57%) vs Rumor Mill alone 26 / 50
(52%); pass^3 over 20 claims: Rumor Mill 0.55, never-wrong-on-its-own 0.75. See plan/5 "Results".

**Left:** FEVER test half and FEVER control eval, `npm run e2e` on a Mac, reflections
(`docs/reflections/<name>.md`, everyone), AC-11 walkthrough, demo rehearsal. Details in plan/5 "Left".

## Status (Sun 11/29, evening)

**Built, real-model tested, and benchmarked.** Everything is on `main`: backend, API, frontend, web/FEVER/AVeriTeC retrieval, harness, scorer. 115 backend tests, 3 frontend unit tests, and the AC-6 browser test pass.

- **Real model:** new team key works with `gpt-5.6-luna` ($0.20 / $1.20 per 1M input / output tokens). Prompts are v2, tuned on the dev claims only.
- **Benchmark done** (planned for Wed 12/2): 160 held-out runs + 30 reliability repeats, $3.71. Results in `bench/results/heldout/` and `bench/results/repeats/`; `bench.scorer --check` passes. Accuracy B0 → B3: FEVER 0.65 → 0.85, AVeriTeC 0.40 → 0.60. **No config difference is significant at n = 20** (paired exact p = 0.22 for B0 → B3).
- **Spend so far:** about $5.70 of the $25 allocation (smoke tests, prompt tuning, benchmark), leaving plenty for demo runs.

**Left before the demo:**
1. **Analysis and slides** (Ceyda): starting points are in her file.
2. **Demo look and feel, graph grouping, fixes from real runs** (Jenna).
3. **AC-11 setup walkthrough** by Jenna or Ceyda; choose 2-3 demo claims; rehearse Thursday.

Per-person remaining work is in each part's file. The setup walkthrough checklist (AC-11) is [plan/ac11-setup-walkthrough.md](plan/ac11-setup-walkthrough.md).

## Scope: the full spec, nothing cut

We build everything in the spec, stretch goals included. To fit that into six days, we front-load: the backend core and contracts get done **Saturday night and Sunday**, so the rest of the week goes to real runs, the benchmark, and polish.

| Formerly cut item | Status |
|---|---|
| Reliability repeats (FR-32 step 4) | Done Nov 29: `bench/results/repeats/` |
| AC-7 injection fixture suite | **Done**: `test_ac07_injection.py` |
| AC-6 Playwright live-vs-replay test | **Done**: `frontend/e2e/`, real mid-run disconnect |
| Graph filtering and grouping | Filters **done**; grouping **left** (Jenna) |
| AVeriTeC adapter and benchmark | **Done**: adapter checked on the real knowledge store; benchmark run Nov 29 |
| Official AVeriTeC score (stretch) | **Done** (Ceyda): 2024 metric, Q+A Hungarian METEOR, in `bench/scorer.py` |
| FR-24 replay scrubbing (stretch) | **Done**: scrubber + playback |
| FR-2 URL claim extraction (stretch) | **Done**: endpoint + confirm step; untested against a real page and model |

## Fewer hand-offs

Each part depends on the others in as few places as possible. All the hand-offs below are done, so nobody is waiting on another part; no external blockers are left.

- **Part 1 (Nicole)** owns everything inside the backend that the orchestrator calls: contracts, the retrieval interface and its fake, the hard checks, the citation validator, agents, orchestrator, and API.
- **Part 2 (Jenna)** consumes only the event stream and the REST API.
- **Part 3 (Ceyda)** owns retrieval adapters, the benchmark, and the analysis.

| Hand-off | From → To | Status |
|---|---|---|
| `events.py`, `schemas.py`, `sample_run.jsonl` | Part 1 → Parts 2, 3 | **Done (Sat 11/28)** |
| `RetrievalAdapter` interface + `FakeRetrieval` | Part 1 → Part 3 | **Done (Sat 11/28)** |
| `run_investigation(...)` on fakes + REST/SSE API | Part 1 → Parts 2, 3 | **Done (Sat 11/28)**. See README |

The parts:

1. [Backend core: Nicole](plan/1-core-nicole.md)
2. [Frontend: Jenna](plan/2-frontend-jenna.md)
3. [Retrieval and evaluation: Ceyda](plan/3-retrieval-eval-ceyda.md)
4. [Improvement round](plan/4-improvement-round.md)
5. [Control plane (L4): Ceyda](plan/5-control-plane.md)
6. [Trust-signal confirmation (pre-registered Dec 3)](plan/6-trust-signal.md)
7. [Multi-agent vs single agent, powered (pre-registered Dec 3)](plan/7-power-test.md)

## Team checkpoints

| Date | Everyone should have | Status |
|---|---|---|
| **Sat 11/28** | Contracts and retrieval interface on `main`; frontend scaffold rendering the fixture; FEVER and AVeriTeC downloads started | **Done** |
| **Sun 11/29** | **Full backend on fakes:** orchestrator, API, SSE; AC-2, 3, 4, 5, 7 tests passing; FEVER index building | **Done** (FEVER index built) |
| **Mon 11/30** | Frontend on the live API; real web adapter; **smoke test** | **Done** (smoke test Nov 29) |
| **Tue 12/1** | Token cap and held-out size set; held-out samples frozen; held-out benchmark started | **Done** Nov 29: token cap 300k, 20 held-out claims per dataset, benchmark run |
| **Wed 12/2** | Benchmark finished (both datasets), reliability repeats, results table committed | Done early, Nov 29 |
| **Thu 12/3** | Analysis, demo claims chosen, README setup walkthrough by a teammate (AC-11), full rehearsal | |
| **Fri 12/4** | **Demo** | |
| **Wed 12/2** (added) | Control plane built and tested on fakes; rubric docs | **Done** |
| **Before Dec 11** | Control eval run, FEVER test half, reflections, AC-11, rehearsal | Control eval and FEVER test half **done** (Dec 3) |

## Repository layout

```text
final-project/rumor-mill/
  PLAN.md, plan/              this plan
  README.md                   setup and run steps (AC-11)
  backend/
    pyproject.toml
    rumor_mill/
      schemas.py, events.py   shared contracts
      store/                  SQLite; orchestrator is the sole writer
      llm/                    LLMClient, FakeLLM, OpenAI client, cost meter
      retrieval/              interface + fake; web (Tavily), fever (FTS5 index), averitec (knowledge store)
      checks/                 hard checks, citation validator
      agents/prompts.py       role prompts (PROMPT_VERSION)
      orchestrator/           LangGraph stages, limits, budget reserve, B0-B3
      api/                    FastAPI + SSE
      graph.py, report.py     graph and report built from events
      devfakes.py             reactive fake agents + corpus (tests, keyless demo mode)
    scripts/try_real.py       one real investigation, for checking the model path
    tests/                    one test file per acceptance criterion + fixtures
  frontend/                   Vite + React + TypeScript + React Flow; e2e/ (Playwright, AC-6)
  bench/                      harness, scorer, make_samples, samples/ (claims + gold), results/
  data/                       downloads and indexes (gitignored; rebuild per machine)
```

## Benchmark budget and time

40 held-out claims (20 FEVER, 20 AVeriTeC) × 4 configs = 160 runs, plus 30 reliability repeats (5 claims × 3 × B0 and B3). At 2–3 minutes each that's 6–10 hours in sequence, so the harness runs claims concurrently and saves each finished run immediately. It starts Tuesday so a rerun still fits before Wednesday night.

**Actual (Nov 29):** run with concurrency 4 per dataset, the 190 runs took under an hour and cost $3.71.

## Open decisions

- [x] **Demo date:** Friday, December 4: an optional presentation to Google (settled by Nicole, Nov 30).
- [x] **Working OpenAI key:** new key from staff (Nov 29), $25 allocation; works with `gpt-5.6-luna`. Keep it out of files: read it into the shell. Still warn staff about the benchmark's usage spike.
- [x] **Model provider:** `gpt-5.6-luna` for all roles (confirmed by Nicole, Nov 29). Prices: $0.20 / $1.20 per 1M input / output tokens (`RUMOR_MILL_PRICE_INPUT_PER_MTOK=0.20`, `RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=1.20`).
- [x] **Budget:** the new key has a $25 allocation; about $5.70 spent by Nov 29 evening (benchmark included).
- [x] **Tavily:** team key with 1,000 free credits (Nov 29). Keys stay in env vars only.
- [x] **Web User-Agent contact** for Wikipedia's robot policy: the team repo URL (default; `RUMOR_MILL_USER_AGENT` overrides).
- [x] **FEVER corpus:** SQLite FTS5 over the full dump (5,396,106 pages). No subset from gold pages.
- [x] **AVeriTeC knowledge store:** public on the Hugging Face model repo `chenxwh/AVeriTeC`; sampled claims downloaded.
- [x] **AVeriTeC:** date rules checked (the organisers' knowledge store already applies the pre-claim-date cutoff; no code change) and the official score built (Ceyda, Nov 29).

## Working agreements

- Everyone commits straight to `main`. No feature branches, no PRs. Run `git pull --rebase` before you push.
- Stay inside your own part's folders. Before changing `events.py` or `schemas.py`, tell the group chat.
- Run the tests before you push (`cd backend && .venv/bin/pytest -q`; frontend: `npm test`, `npm run e2e`). Don't push a broken `main`.
- Every acceptance criterion gets a test file named after it (`test_ac03_citations.py`).
- Never commit API keys, `.env`, SQLite files, corpora, or raw run logs.
