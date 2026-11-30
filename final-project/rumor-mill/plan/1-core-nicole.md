# Part 1: Backend core (Nicole)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

Part 1 owns everything inside the backend that the orchestrator calls, so nothing here waits on anyone. **Status (Nov 29, evening):** all done and tested against the real model, including live web search; left: the User-Agent contact, the teammate message, demo claims and rehearsal.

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
- [x] **Wikipedia refused our fetches** (403, robot policy: it wants a contact URL or email in the User-Agent). The User-Agent is now configurable (`RUMOR_MILL_USER_AGENT`, in the README). **Team decision:** what contact to put in it (a team page URL or a team email). Until it's set, Wikipedia pages show as unavailable in live runs.
- [x] **Prompts v2** (Nov 29, tuned on dev claims only; `PROMPT_VERSION = "v2"`): label definitions (reasonable inference counts as support; cherry-picking is conflicting_evidence; insufficient only when the evidence doesn't bear on the main point), keyword-style queries with no `site:` or quotes, no repeated queries, open 2-4 results before searching again, one step per reply, no duplicate quotes. Same 50 dev runs as v1 (`bench/results/smoke-dev-v2/`, $1.09): AVeriTeC 11/25 correct (v1: 4/25), FEVER 14/25 (v1: 14/25), about 35% more tokens. Stopped here: 20 dev claims are too few to tune further. Left alone on purpose: FEVER NEI claims answered from world knowledge, and 3 harmful debate revisions on AVeriTeC B3 (a finding for the analysis, not a prompt bug).
- [x] Prices: $0.20 / $1.20 per 1M input / output tokens (OpenAI pricing page, Nov 29); pass as `RUMOR_MILL_PRICE_INPUT_PER_MTOK=0.20 RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=1.20`. Smoke test done (see Ceyda's file and `bench/results/smoke-dev/`).
- [x] `Limits.token_cap` = 300,000 (1.5x the largest smoke run). Fixed from real runs: back-to-back step objects, and invalid replies not counted toward spend.

## Thu 12/3

- [ ] AC-11 walkthrough by Jenna or Ceyda ([checklist](ac11-setup-walkthrough.md)); fix whatever README gaps it finds.
- [ ] Choose 2–3 demo claims; rehearse with the demo reserve.
