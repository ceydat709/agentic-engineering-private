# Rumor Mill: Implementation Plan

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`)
Written: November 28, 2026. Demo: **Friday, December 4, 2026**.
Requirements: [spec](../design/spec-template.md). Design: [design](../design/design-template.md).

> The course README still lists demos on December 11. Confirm the date with staff.

## Status (Sun 11/29, early morning)

Everything that doesn't need an API key is built, tested, and on `main`: backend, API, frontend, web/FEVER/AVeriTeC retrieval, harness, scorer, frozen samples. 96 backend tests, 3 frontend unit tests, and the AC-6 browser test pass, all on fakes. Nothing has run against a real model yet.

Most of it was built by Nicole over the weekend, beyond Part 1, to keep things moving; each part's file says what's done and what's left for its owner.

**Blocked, in order of urgency:**
1. **OpenAI key:** the team key returns `401 Incorrect API key` (likely revoked or rotated after Studio 10). Ask staff for a working one. Every real run waits on this.
2. **Tavily key** for live web search in the app demo: free at app.tavily.com.
3. ~~AVeriTeC knowledge store~~: resolved Nov 29. It's public (no access request); the 30 sampled claims' files are downloaded (`bench.fetch_averitec_store`).

Per-person remaining work is in each part's file. The setup walkthrough checklist (AC-11) is [plan/ac11-setup-walkthrough.md](plan/ac11-setup-walkthrough.md).

## Scope: the full spec, nothing cut

We build everything in the spec, stretch goals included. To fit that into six days, we front-load: the backend core and contracts get done **Saturday night and Sunday**, so the rest of the week goes to real runs, the benchmark, and polish.

| Formerly cut item | Status |
|---|---|
| Reliability repeats (FR-32 step 4) | Harness supports `--repeats`; **runs pending** (Ceyda, Wed 12/2) |
| AC-7 injection fixture suite | **Done**: `test_ac07_injection.py` |
| AC-6 Playwright live-vs-replay test | **Done**: `frontend/e2e/`, real mid-run disconnect |
| Graph filtering and grouping | Filters **done**; grouping **left** (Jenna) |
| AVeriTeC adapter and benchmark | Adapter **done** and checked on the real knowledge store; **runs pending** (Ceyda) |
| Official AVeriTeC score (stretch) | **Not started** (Ceyda) |
| FR-24 replay scrubbing (stretch) | **Done**: scrubber + playback |
| FR-2 URL claim extraction (stretch) | **Done**: endpoint + confirm step; untested against a real page and model |

## Fewer hand-offs

Each part depends on the others in as few places as possible. All the hand-offs below are done, so nobody is waiting on another part; the remaining blockers are external (keys and dataset access, above).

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

## Team checkpoints

| Date | Everyone should have | Status |
|---|---|---|
| **Sat 11/28** | Contracts and retrieval interface on `main`; frontend scaffold rendering the fixture; FEVER and AVeriTeC downloads started | **Done** |
| **Sun 11/29** | **Full backend on fakes:** orchestrator, API, SSE; AC-2, 3, 4, 5, 7 tests passing; FEVER index building | **Done** (FEVER index built) |
| **Mon 11/30** | Frontend on the live API; real web adapter; **smoke test** | Frontend + web adapter **done**; smoke test **blocked on the OpenAI key** |
| **Tue 12/1** | Token cap and held-out size set; held-out samples frozen; held-out benchmark started | Samples **frozen** (10 dev + 20 held-out per dataset); the rest waits on the smoke test |
| **Wed 12/2** | Benchmark finished (both datasets), reliability repeats, results table committed | |
| **Thu 12/3** | Analysis, demo claims chosen, README setup walkthrough by a teammate (AC-11), full rehearsal | |
| **Fri 12/4** | **Demo** | |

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

## Open decisions

- [ ] **Demo date:** confirm December 4 with staff (the README says December 11).
- [x] **Working OpenAI key:** new key from staff (Nov 29), $25 allocation; works with `gpt-5.6-luna`. Keep it out of files: read it into the shell. Still warn staff about the benchmark's usage spike.
- [x] **Model provider:** `gpt-5.6-luna` for all roles (confirmed by Nicole, Nov 29). Its per-token prices still need to go in the `RUMOR_MILL_PRICE_*` env vars before capped runs.
- [ ] **Budget:** set aside for now (Nicole, Nov 29). Studio records show at least ~$2.80 spent (~$8.60 if Studio 02 used the key; Studio 10 unrecorded), so plan around ~$15 until staff say otherwise.
- [ ] **Tavily:** someone creates a free-tier key. Keys stay in env vars only.
- [x] **FEVER corpus:** SQLite FTS5 over the full dump (5,396,106 pages). No subset from gold pages.
- [x] **AVeriTeC knowledge store:** public on the Hugging Face model repo `chenxwh/AVeriTeC`; sampled claims downloaded.
- [ ] **AVeriTeC:** its date rules, and the official scorer's input format.

## Working agreements

- Everyone commits straight to `main`. No feature branches, no PRs. Run `git pull --rebase` before you push.
- Stay inside your own part's folders. Before changing `events.py` or `schemas.py`, tell the group chat.
- Run the tests before you push (`cd backend && .venv/bin/pytest -q`; frontend: `npm test`, `npm run e2e`). Don't push a broken `main`.
- Every acceptance criterion gets a test file named after it (`test_ac03_citations.py`).
- Never commit API keys, `.env`, SQLite files, corpora, or raw run logs.
