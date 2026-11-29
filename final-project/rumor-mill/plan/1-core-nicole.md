# Part 1: Backend core (Nicole)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

Part 1 owns everything inside the backend that the orchestrator calls, so nothing here waits on anyone. It hands Parts 2 and 3 exactly two things: the contracts (done) and a working `run_investigation` + API (Sunday).

## Folders

```text
backend/pyproject.toml
backend/rumor_mill/schemas.py, events.py
backend/rumor_mill/store/, llm/, checks/, agents/, orchestrator/, api/
backend/rumor_mill/retrieval/base.py, fake.py     (interface; Ceyda writes the real adapters)
backend/tests/
README.md
```

## Sat 11/28 (tonight)

- [x] `pyproject.toml`; `.gitignore`
- [x] `schemas.py`: records, agent outputs (step-based agents), `Limits`, `RunConfig` with B0–B3 flags
- [x] `events.py`: envelope, 17 event types, a payload model per type, graph mapping for the frontend
- [x] `llm/`: `LLMClient` interface, scriptable `FakeLLM` that records every input, `CostMeter` with caps
- [x] `store/`: SQLite tables, event writer with gap-free sequence numbers, persist-before-notify, fail-on-restart
- [x] `tests/fixtures/sample_run.jsonl`: one full B3 run covering every event type, generated through the real store
- [x] `retrieval/base.py` + `fake.py`: `RetrievalAdapter` interface (`search`, `open`) and a scriptable fake → **push tonight for Ceyda**
- [x] `checks/`: quote match, canonical URL + hash dedupe, availability, dates, citation validator, corroboration count

## Sun 11/29: the whole backend on fakes (done early, Sat night)

- [x] Agents: step loop for Research, Skeptic, and Single (B0); Source Evaluator; Adjudicator. One repair attempt on invalid output.
- [x] Orchestrator: parallel isolated first pass, evaluation, bounded debate with early stop, adjudication with one recheck, 20% token reserve, time limits, cancel. B0–B3 via flags. Exposed as `run_investigation(claim, config, retrieval, llm, store)`.
- [x] API: all routes from the design, SSE resuming from `Last-Event-ID`, conflict on a second run, localhost only, `fail_unfinished` on startup.
- [x] `POST /api/claims/extract` (FR-2): fetch a URL through the web adapter, extract one candidate claim for the user to confirm.
- [x] Tests: AC-2 isolation, AC-3 citations, AC-4 limits, AC-5 statuses (including a process kill), AC-7 injection fixtures.
- [x] Push and tell Jenna and Ceyda that `run_investigation` and the API are live.

## Mon 11/30: real model

- [x] OpenAI client written (`llm/openai_client.py`); not yet run against the real API.

- [ ] First prompts are in `agents/prompts.py` (v1). Tune them on smoke-test output.
- [ ] **Before any real call:** the team confirms `gpt-5.6-luna`, its prices, and the remaining budget.
- [ ] Smoke test with Ceyda's harness: 20 dev claims in B3, 5 each in B0–B2, $7 cap.

## Tue 12/1 – Thu 12/3

- [ ] Set the token cap from smoke-test cost; fix issues from real runs.
- [ ] README setup steps; teammate walkthrough (AC-11).
- [ ] Choose 2–3 demo claims; rehearse Thursday with the $5 demo reserve.
