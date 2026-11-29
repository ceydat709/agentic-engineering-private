# Rumor Mill: Implementation Plan

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`)
Written: November 28, 2026. Demo: **Friday, December 4, 2026**.
Requirements: [spec](../design/spec-template.md). Design: [design](../design/design-template.md).

> The course README still lists demos on December 11. Confirm the date with staff.

## Status (Sun 11/29, early morning)

Everything that doesn't need an API key is built, tested, and on `main`: backend, API, frontend, web/FEVER/AVeriTeC retrieval, harness, scorer, frozen samples. 96 backend tests, 3 frontend unit tests, and the AC-6 browser test pass, all on fakes.

**Blocked, in order of urgency:**
1. **OpenAI key:** the team key returns `401 Incorrect API key` (likely revoked or rotated after Studio 10). Ask staff for a working one. Every real run waits on this.
2. **Tavily key** for live web search in the app demo: free at app.tavily.com.
3. **AVeriTeC knowledge store:** gated on Hugging Face; someone has to request access (see Part 3).

Per-person remaining work is in each part's file. The setup walkthrough checklist (AC-11) is [plan/ac11-setup-walkthrough.md](plan/ac11-setup-walkthrough.md).

## Scope: the full spec, nothing cut

We build everything in the spec, stretch goals included. To fit that into six days, we front-load: the backend core and contracts get done **Saturday night and Sunday**, so the rest of the week goes to real runs, the benchmark, and polish.

| Formerly cut item | Owner | Target |
|---|---|---|
| Reliability repeats (FR-32 step 4) | Ceyda | Wed 12/2 |
| AC-7 injection fixture suite | Nicole | Sun 11/29 |
| AC-6 Playwright live-vs-replay test | Jenna | Tue 12/1 |
| Graph filtering and grouping | Jenna | Mon 11/30 |
| AVeriTeC adapter and benchmark | Ceyda | Mon 11/30 – Wed 12/2 |
| Official AVeriTeC score (stretch) | Ceyda | Wed 12/2 |
| FR-24 replay scrubbing (stretch) | Jenna | Tue 12/1 |
| FR-2 URL claim extraction (stretch) | Nicole (endpoint), Jenna (UI) | Mon 11/30 |

## Fewer hand-offs

Each part depends on the others in as few places as possible:

- **Part 1 (Nicole)** owns everything inside the backend that the orchestrator calls: contracts, the retrieval *interface* and its fake, the hard checks, the citation validator, agents, orchestrator, and API. Nothing in Part 1 waits on anyone.
- **Part 2 (Jenna)** consumes only the event stream and the REST API. She builds from the fixture now, and switches to the live API once it exists. **One hand-off.**
- **Part 3 (Ceyda)** implements real retrieval adapters against Part 1's interface, and the benchmark against `run_investigation`. **Two hand-offs, both from Part 1, both by Sunday.**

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

| Date | Everyone should have |
|---|---|
| **Sat 11/28 (tonight)** | Contracts and retrieval interface on `main`; frontend scaffold rendering the fixture; FEVER and AVeriTeC downloads started |
| **Sun 11/29** | **Full backend on fakes:** orchestrator, API, SSE; AC-2, 3, 4, 5, 7 tests passing; FEVER index building |
| **Mon 11/30** | Frontend on the live API; real web adapter; **smoke test** (once model and budget are confirmed) |
| **Tue 12/1** | Token cap and held-out size set; held-out samples frozen; held-out benchmark started |
| **Wed 12/2** | Benchmark finished (both datasets), reliability repeats, results table committed |
| **Thu 12/3** | Analysis, demo claims chosen, README setup walkthrough by a teammate (AC-11), full rehearsal |
| **Fri 12/4** | **Demo** |

## Repository layout

```text
final-project/rumor-mill/
  PLAN.md, plan/              this plan
  README.md                   setup and run steps (AC-11)
  backend/
    pyproject.toml
    rumor_mill/
      schemas.py, events.py   shared contracts                         (Part 1)
      store/                  SQLite; orchestrator is the sole writer  (Part 1)
      llm/                    LLMClient, FakeLLM, OpenAI client, cost  (Part 1)
      retrieval/base.py, fake.py   interface + fake                    (Part 1)
      retrieval/web.py, fever.py, averitec.py   real adapters          (Part 3)
      checks/                 hard checks, citation validator          (Part 1)
      agents/                 prompts + role wrappers                  (Part 1)
      orchestrator/           graph, limits, budget reserve, B0-B3     (Part 1)
      api/                    FastAPI + SSE                            (Part 1)
    tests/                    one test file per acceptance criterion
  frontend/                   Vite + React + TypeScript + React Flow   (Part 2)
  bench/                      harness, scorer, results                 (Part 3)
```

## Benchmark budget and time

40 held-out claims (20 FEVER, 20 AVeriTeC) × 4 configs = 160 runs, plus 30 reliability repeats (5 claims × 3 × B0 and B3). At 2–3 minutes each that's 6–10 hours in sequence, so the harness runs claims concurrently and saves each finished run immediately. It starts Tuesday so a rerun still fits before Wednesday night.

## Open decisions (resolve by Monday morning, before money is spent)

- [ ] **Demo date:** confirm December 4 with staff (the README says December 11).
- [ ] **Budget:** how much of the $25 is left after the studios? Check the OpenAI usage page.
- [ ] **Model provider:** confirm `gpt-5.6-luna` for all roles (course rule: confirm before any real API calls), and its per-token prices (set as env vars).
- [ ] **Tavily:** someone creates a free-tier key. Keys stay in env vars only.
- [ ] **FEVER corpus:** SQLite FTS5 over the full dump (about 5.4M pages). A subset built from gold evidence pages would leak answers.
- [ ] **AVeriTeC:** date rules for the knowledge store, and the official scorer's input format.

## Working agreements

- Everyone commits straight to `main`. No feature branches, no PRs. Run `git pull --rebase` before you push.
- Stay inside your own part's folders. Before changing `events.py` or `schemas.py`, tell the group chat.
- Run the tests before you push (`cd backend && .venv/bin/pytest -q`). Don't push a broken `main`.
- Every acceptance criterion gets a test file named after it (`test_ac03_citations.py`).
- Never commit API keys, `.env`, SQLite files, corpora, or raw run logs.
