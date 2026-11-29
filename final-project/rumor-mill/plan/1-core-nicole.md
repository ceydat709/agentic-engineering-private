# Part 1: Backend core (Nicole)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

You own the orchestrator, which is the critical path: the API, the frontend, and the benchmark harness all call it. You also own the shared contracts that the other two parts build on.

## Folders you own

```text
backend/pyproject.toml
backend/rumor_mill/schemas.py, events.py     (shared contracts; tell the group before changing them)
backend/rumor_mill/store/
backend/rumor_mill/llm/
backend/rumor_mill/agents/
backend/rumor_mill/orchestrator/
backend/rumor_mill/api/
backend/tests/fixtures/sample_run.jsonl
README.md                                    (setup steps)
```

## Tasks

### Sat 11/28 – Sun 11/29: contracts (push to `main` by Sunday evening)

- [ ] `pyproject.toml`: FastAPI, LangGraph, SQLAlchemy, Pydantic, OpenAI SDK, pytest.
- [ ] `events.py`: the envelope (`sequence`, `investigation_id`, `event_type`, `agent_id`, `timestamp`, `payload`), the `EventType` enum, and a payload schema per type.
- [ ] `schemas.py`: `Source`, `Evidence`, `FirstPassOutput`, `EvaluationOutput`, `DebateMessage`, `Verdict`, `RecheckRequest`, `Limits` (starting values from the spec).
- [ ] `llm/`: an `LLMClient` interface, a scriptable `FakeLLM`, and a cost meter.
- [ ] `tests/fixtures/sample_run.jsonl`: a hand-written event stream for one full run. Jenna builds from it, so cover every event type.
- [ ] `store/`: SQLAlchemy models for events, sources, evidence, investigations, and benchmark runs; an event writer that assigns sequence numbers.
- [ ] Start the LangGraph first pass: Research and Skeptic in parallel, with isolated contexts.

### Mon 11/30: orchestrator on fakes

- [ ] Evaluation stage: call Ceyda's hard checks, then the Source Evaluator. New evidence only.
- [ ] Bounded debate: up to 2 simultaneous rounds, early stop when neither agent raises a challenge or request, 2 follow-up searches per agent per round.
- [ ] Adjudication: one recheck (orchestrator runs up to 2 searches), 20% token reserve, one repair attempt, `inconclusive` on failure.
- [ ] Config flags for B1–B3 (Ceyda builds B0).
- [ ] `test_ac02_isolation.py`: a marker string in one agent's evidence never appears in the other's first-pass input.
- [ ] `test_ac04_limits.py`: fakes that always ask for more work; no limit exceeded, no third round, the Adjudicator still runs.

### Tue 12/1: API (full app on fakes by evening)

- [ ] Routes: `POST /api/investigations`, `GET /{id}`, `/{id}/events` (SSE, resumes from `Last-Event-ID`), `/{id}/graph`, `/{id}/report`, `POST /{id}/cancel`.
- [ ] Return a conflict error if an investigation is already running.
- [ ] On startup, mark any `running` investigation as `failed` and record why.
- [ ] Bind to localhost only.
- [ ] `test_ac05_status.py`: cancel, a repeatedly invalid Adjudicator, and a backend kill and restart all end in the right status.

### Wed 12/2: real model + smoke test

- [ ] Real prompts for Research, Skeptic, Source Evaluator, and Adjudicator. Retrieved text goes in delimited data blocks.
- [ ] Token and cost metering per run.
- [ ] **Before any real call:** the team confirms `gpt-5.6-luna` and the remaining budget.
- [ ] Run the smoke test with Ceyda's harness (10 dev claims in B3, 3 each in B0–B2, $7 cap).
- [ ] Set the per-run token cap from the measured cost.

### Thu 12/3: hardening + demo

- [ ] Fix issues from real runs.
- [ ] Pick 2–3 demo claims and check that each runs cleanly live.
- [ ] Write the setup steps in `README.md`.

### Fri 12/4

- [ ] Rehearse in the morning, using the $5 demo reserve.

## You deliver to the others

| What | To | By |
|---|---|---|
| `events.py`, `schemas.py`, `sample_run.jsonl` | Jenna, Ceyda | Sun 11/29 |
| `FakeLLM` | Ceyda | Sun 11/29 |
| An orchestrator callable as `run_investigation(claim, config, retrieval)` | Ceyda (harness) | Mon 11/30 |
| Running API with SSE | Jenna | Tue 12/1 |

## You need from the others

| What | From | By |
|---|---|---|
| `RetrievalAdapter` interface + fake | Ceyda | Sun 11/29 |
| Hard checks + citation validator | Ceyda | Mon 11/30 |
| Harness with spend cap | Ceyda | Wed 12/2 |

## If you fall behind

If the orchestrator isn't running on fakes by Monday night, tell the group. Ceyda then builds the harness against a stub that returns canned results, and Jenna keeps working from the fixture stream.
