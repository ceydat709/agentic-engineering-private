# Part 1: Backend core (Nicole)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

Part 1 owns everything inside the backend that the orchestrator calls, so nothing here waits on anyone. **Status (Nov 29, evening):** all done and tested against the real model, including live web search; left: the teammate message, demo claims and rehearsal.

## Folders

```text
backend/pyproject.toml
backend/rumor_mill/schemas.py, events.py
backend/rumor_mill/store/, llm/, checks/, agents/, orchestrator/, api/
backend/rumor_mill/retrieval/base.py, fake.py
backend/rumor_mill/graph.py, report.py, devfakes.py
backend/scripts/, backend/tests/
README.md
```

## Sat 11/28

- [x] `pyproject.toml`; `.gitignore`
- [x] `schemas.py`: records, agent outputs (step-based agents), `Limits`, `RunConfig` with B0–B3 flags
- [x] `events.py`: envelope, 17 event types, a payload model per type, graph mapping for the frontend
- [x] `llm/`: `LLMClient` interface, scriptable `FakeLLM` that records every input, `CostMeter` with caps
- [x] `store/`: SQLite tables, event writer with gap-free sequence numbers, persist-before-notify, fail-on-restart, UTC timestamps
- [x] `tests/fixtures/sample_run.jsonl`: one full B3 run covering every event type, generated through the real store (plus `sample_graph.json` for the frontend parity test)
- [x] `retrieval/base.py` + `fake.py`: `RetrievalAdapter` interface and a scriptable fake; benchmark contract (one sentence per line)
- [x] `checks/`: quote match, canonical URL + hash dedupe, availability, citation validator, corroboration count

## Backend on fakes (planned Sun 11/29; done Sat night)

- [x] Agents: step loop for Research, Skeptic, and Single (B0); Source Evaluator; Adjudicator; claim extractor (FR-2). One repair attempt on invalid output.
- [x] Orchestrator: parallel isolated first pass, evaluation, bounded debate with early stop, adjudication with one recheck, 20% token reserve, time limits, cancel; B0–B3 via flags; `run_investigation(...)`. An agent that runs out of budget ends with "insufficient evidence" instead of failing, so the run still reaches the Adjudicator.
- [x] Untrusted text fenced: a page can't close its data block early.
- [x] Claim dates: recency in days; warning when a source was published after the claim.
- [x] API: all routes from the design, SSE resuming after `Last-Event-ID` or `?after=N`, conflict on a second run, localhost only, `fail_unfinished` on startup, keyless demo mode.
- [x] `POST /api/claims/extract` (FR-2): fetch a URL through the web adapter, extract one candidate claim for the user to confirm.
- [x] Tests: AC-1 per config, AC-2 isolation, AC-3 citations, AC-4 limits, AC-5 statuses (including a process kill), AC-7 injection.
- [ ] **Tell Jenna and Ceyda** that everything is on `main` and what's left for them (message drafted; not sent yet).

## Also built over the weekend (outside Part 1, to keep things moving)

- [x] Web adapter (Tavily + Trafilatura) with private-address guard: Part 3
- [x] FEVER download, index (5.4M pages), and adapter; AVeriTeC adapter; frozen samples: Part 3
- [x] Benchmark harness and scorer (AC-8, AC-9, AC-10 tests): Part 3
- [x] Frontend, including replay, URL claims, and the AC-6 browser test: Part 2

## Real model

- [x] OpenAI client (`llm/openai_client.py`) sends strict-mode schemas; offline tests check every response model converts.
- [x] Model confirmed: `gpt-5.6-luna` for all roles (Nov 29).
- [x] **Working key.** New key from staff (Nov 29); the old one was dead. Still delete the dead key's `backend/.env` (gitignored).
- [x] First real investigation with `scripts/try_real.py` on the fake corpus (Nov 29): B3 completed in 59 s with a validated Refuted verdict, 35 model calls, 55,050 input and 4,892 output tokens. Seen: Research cited the same quote 4 times (flagged as duplicates, but noisy in the graph), and 18 searches over a 5-document corpus. Prompt tuning should cut both.
- [x] **Live web run** (Nov 29, Tavily key from the team, 1,000 free credits; one basic search = 1 credit, page fetches are free, so 45+ runs even at the search limits): B3 on the Great Wall claim completed in 59 s, Refuted, 7 real pages (NASA, JAXA, Scientific American), 5 citations, 1 quote excluded by the hard check, about $0.02.
- [x] **URL claim extraction on real pages** (Nov 29): a Scientific American article gave a checkable claim with an exact quote; a BBC link that now redirects to a headline list correctly returned no claim.
- [x] **Wikipedia refused our fetches** (403, robot policy: it wants a contact URL or email in the User-Agent). The User-Agent is now configurable (`RUMOR_MILL_USER_AGENT`, in the README). The default now carries the team repo URL (Nicole's choice, Nov 29); Wikipedia accepts it.
- [x] **Prompts v2** (Nov 29, tuned on dev claims only; `PROMPT_VERSION = "v2"`): label definitions (reasonable inference counts as support; cherry-picking is conflicting_evidence; insufficient only when the evidence doesn't bear on the main point), keyword-style queries with no `site:` or quotes, no repeated queries, open 2-4 results before searching again, one step per reply, no duplicate quotes. Same 50 dev runs as v1 (`bench/results/smoke-dev-v2/`, $1.09): AVeriTeC 11/25 correct (v1: 4/25), FEVER 14/25 (v1: 14/25), about 35% more tokens. Stopped here: 20 dev claims are too few to tune further. Left alone on purpose: FEVER NEI claims answered from world knowledge, and 3 harmful debate revisions on AVeriTeC B3 (a finding for the analysis, not a prompt bug).
- [x] Prices: $0.20 / $1.20 per 1M input / output tokens (OpenAI pricing page, Nov 29); pass as `RUMOR_MILL_PRICE_INPUT_PER_MTOK=0.20 RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=1.20`. Smoke test done (see Ceyda's file and `bench/results/smoke-dev/`).
- [x] `Limits.token_cap` = 300,000 (1.5x the largest smoke run). Fixed from real runs: back-to-back step objects, and invalid replies not counted toward spend.

## Thu 12/3

- [ ] AC-11 walkthrough by Jenna or Ceyda ([checklist](ac11-setup-walkthrough.md)); fix whatever README gaps it finds.
- [x] **Demo claims chosen** (Dec 3; live B3 runs with `gpt-5.6-luna` + web search, about $0.08 for 4 runs, 25–50 s each).
  All verdicts right, every citation validated:

  | # | Claim | Verdict | Why it's in the demo |
  |---|---|---|---|
  | 1 | The Great Wall of China is visible from space with the naked eye. | Refuted | Safe opener: NASA page + China's first astronaut quoted ("I did not see the Great Wall from space") |
  | 2 | Octopuses have three hearts. | Supported | Shows it doesn't just say "false"; three independent sources |
  | 3 | Humans have five senses. | Conflicting evidence | Shows nuance: "true as the everyday list, misleading as science" (proprioception, vestibular sense) |

  - **Backup / honest-failure example:** "Napoleon Bonaparte was unusually short." Refuted (right), but two cited French
    measurement quotes are tagged *supports* although they put him at about 1.686 m (average); the rater's own warning says
    the stance may be wrong. This is failure mode 6 in RESULTS_AND_LIMITS ("quote ≠ support"); use it only on purpose.
  - **No live run showed disagreement:** the investigators agreed after the first pass on all four. To show escalation, use
    the **Two-worker check** page or the benchmark numbers (they disagree on about 15% of claims).
  - **Demo database:** `data/demo-live.sqlite` (gitignored), so **Past investigations** lists only these runs. Start the
    backend with `RUMOR_MILL_LLM=openai RUMOR_MILL_RETRIEVAL=web RUMOR_MILL_DB=sqlite:///<abs path>/data/demo-live.sqlite`
    plus the price env vars and both keys. Only one investigation runs at a time (the API returns 409 otherwise).
  - **Found while testing:** a bad OpenAI key's error message (which includes part of the key) is stored and shown in the
    app as-is; `usage.cost_usd` is 0 for app investigations (no cost meter outside the control plane; not shown in the UI).
    **Both fixed Dec 3 (Ceyda):** keys are redacted before anything is stored, streamed or returned to a model
    (`rumor_mill/redact.py`, `tests/test_redact_keys.py`); app runs get a cost meter when prices are set
    (`test_app_runs_record_their_cost_when_prices_are_set`).
- [x] **Demo switched to B4** (Dec 3, evening): the configuration the plan/7 result is about. The app now reads
  `RUMOR_MILL_CONFIG` (default B3; `test_app_config_comes_from_the_environment`). Demo backend: `RUMOR_MILL_CONFIG=B4`,
  `RUMOR_MILL_DB=sqlite:///<abs path>/data/demo-b4.sqlite` (the B3 runs stay in `demo-live.sqlite`), Nicole's own key.
  Live B4 runs, about $0.12 for 4:

  | # | Claim | B4 verdict | Notes |
  |---|---|---|---|
  | 1 | Albert Einstein failed math in school. | Refuted | New opener: his 1896 grades (top marks in algebra, geometry, physics), the myth's origin (Time) |
  | 2 | Octopuses have three hearts. | Supported | Three sources |
  | 3 | Humans have five senses. | Conflicting evidence | Everyday list vs. the science |
  | – | The Great Wall of China is visible from space with the naked eye. | Conflicting evidence | **Not the opener on B4.** B3 said Refuted; B4 cites Cernan and Ed Lu's reported low-orbit sightings as a real, unresolved disagreement. Defensible, and a good answer to "does it overclaim?", but not a clean opener. Not rerun to get a different label. |
- [x] **Limitations slide, run live on B4** (Dec 3, one run each, not rerun; $0.07; both in `demo-b4.sqlite`):

  | Failure mode | Claim | Gold | B4 said | What to point at |
  |---|---|---|---|---|
  | "Not mentioned" read as "false" | The Road to El Dorado stars three cats. (FEVER) | NOT ENOUGH INFO | Refuted | Its own uncertainty note: the cast list "does not independently prove that no cats appear", yet it still refutes. (Its Metacritic citation even lists a Jaguar.) |
  | True-but-misleading read as "false" | Twitter now putting warnings on tweets that are just unedited clips of Biden saying he would end fracking (AVeriTeC) | Conflicting / cherry-picking | Refuted | Its qualifications admit Twitter *did* show a read-before-retweet prompt on election tweets; the claim is misleading, not false. |

  Rates behind them: FEVER power split, B4 called 38 of 117 *NOT ENOUGH INFO* claims refuted; AVeriTeC test, 5 of 13
  *Conflicting* claims refuted. Part of the first is FEVER's strict labelling (only explicit contradiction counts).
- [x] **Modern demo claims** (Dec 3, night; B4, live web search, one run each, all six reported, $0.16; the
  3-minute script, `docs/DEMO_SCRIPT.md`, uses the first two):

  | Claim | B4 verdict | Notes |
  |---|---|---|
  | The viral photo of Pope Francis in a white puffer jacket was a real photograph. | Refuted | **Live claim.** BuzzFeed, Snopes, Lead Stories, Vatican photo service via AFP; traced to r/midjourney (Mar 24, 2023). Rehearsal rerun: Refuted again (Full Fact, Snopes, Soch Fact Check), 40 s |
  | Ozempic was originally approved to treat type 2 diabetes, not weight loss. | Supported | **Replay.** 2017 diabetes approval; notes the weight-loss approval went to Wegovy |
  | The United States formally left the Paris climate agreement in January 2025. | Refuted | Expected Conflicting. Notified Jan 27, 2025; effective Jan 27, 2026 (UN) |
  | Drinking a glass of red wine every day is good for your heart. | Refuted | Expected Conflicting. AHA and WHO; acknowledges observational studies |
  | Google's Gemini chatbot was originally called Bard. | Supported | Google's own announcement |
  | Nvidia became the first company to reach a $5 trillion market value. | Supported | One source only |
- [ ] Rehearse with the demo reserve.
