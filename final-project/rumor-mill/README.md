# Rumor Mill

Multi-agent fact-checking with a live, inspectable evidence graph. Plan: [PLAN.md](PLAN.md).

## Backend setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
cd final-project/rumor-mill/backend
uv venv .venv
uv pip install -e ".[dev]"
.venv/bin/pytest -q
```

No API keys are needed for tests: they run on `FakeLLM` and `FakeRetrieval`.

## Run the app

Two terminals. The backend runs in keyless demo mode by default (fake agents over a tiny corpus), so the whole UI works without API keys.

```bash
cd final-project/rumor-mill/backend && .venv/bin/uvicorn --factory rumor_mill.api.app:create_app --host 127.0.0.1 --port 8000
```

```bash
cd final-project/rumor-mill/frontend && npm install && npm run dev
```

Open http://127.0.0.1:5173. The Vite dev server proxies `/api` to the backend. **Sample run** plays the recorded fixture without a backend. Frontend tests: `npm test` (includes a check that the frontend graph builder matches the backend's on the fixture).

## Run the API

Keyless demo mode (fake agents over a tiny fake corpus; the default, so the frontend can develop against a real server):

```bash
cd final-project/rumor-mill/backend
.venv/bin/uvicorn --factory rumor_mill.api.app:create_app --host 127.0.0.1 --port 8000
```

Then try the claim "The Great Wall of China is visible from space with the naked eye."

| Env var | Values | Default |
|---|---|---|
| `RUMOR_MILL_LLM` | `fake`, `openai` | `fake` |
| `RUMOR_MILL_RETRIEVAL` | `fake`, `web` | `fake` |
| `RUMOR_MILL_DB` | SQLite URL | `sqlite:///rumor_mill.sqlite` (gitignored) |
| `RUMOR_MILL_FAKE_DELAY` | seconds per fake model call | `0.4` |
| `OPENAI_API_KEY` | only with `RUMOR_MILL_LLM=openai` | unset |
| `TAVILY_API_KEY` | only with `RUMOR_MILL_RETRIEVAL=web` | unset |
| `RUMOR_MILL_PRICE_INPUT_PER_MTOK`, `RUMOR_MILL_PRICE_OUTPUT_PER_MTOK` | USD per million tokens, for spend caps | unset |

**Do not set `RUMOR_MILL_LLM=openai` until the team has confirmed the model and budget.** That client has not been run against the real API yet.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/investigations` `{"claim": "..."}` | Start; `409` if one is already running |
| `GET /api/investigations` | Past investigations, newest first |
| `GET /api/investigations/{id}` | Status and summary |
| `GET /api/investigations/{id}/events` | SSE; resumes after `Last-Event-ID` (or `?after=N`); closes after the final status |
| `GET /api/investigations/{id}/graph` | `{nodes, edges}` rebuilt from events |
| `GET /api/investigations/{id}/report` | Verdict, resolved citations, positions, excluded evidence |
| `POST /api/investigations/{id}/cancel` | Cancel a running investigation |
| `POST /api/claims/extract` `{"url": "..."}` | Propose one claim from an article (needs `RUMOR_MILL_RETRIEVAL=web`) |

## Calling the orchestrator directly (benchmark harness)

```python
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import RunConfig
result = await run_investigation(claim, RunConfig(config_id="B2"), retrieval, llm, store,
                                 claim_id="fever-123", cost_meter=meter)
# result.status, result.verdict, result.usage
```

## Shared contracts

- `backend/rumor_mill/events.py`: event envelope, event types, payloads, and how each event maps onto the graph.
- `backend/rumor_mill/schemas.py`: records and agent outputs.
- `backend/rumor_mill/retrieval/base.py`: the `RetrievalAdapter` interface real adapters implement.
- `backend/tests/fixtures/sample_run.jsonl`: a complete recorded run. Regenerate with `python -m tests.fixtures.make_sample_run` from `backend/`.

## Benchmark

Run from `final-project/rumor-mill/`. Claims files have no labels; gold labels live in a separate file that only the scorer reads.

```bash
backend/.venv/bin/python -m bench.harness --claims bench/samples/example_claims.jsonl --split dev --out bench/runs/example --repeats 2
backend/.venv/bin/python -m bench.scorer --runs bench/runs/example/runs.jsonl --gold bench/samples/example_gold.jsonl --out bench/results/example
```

- `--configs B0 B1 B2 B3`, `--retrieval fake|fever|averitec` (never `web`), `--llm fake|openai`, `--concurrency N`, `--repeats N`.
- `--cap-usd` is required with `--llm openai`; the harness stops starting work `--safety-margin-usd` (default $0.25) below it. Prices come from `--price-in/--price-out` or the `RUMOR_MILL_PRICE_*` env vars.
- Each finished run is appended to `runs.jsonl` immediately. Rerunning the same command resumes: finished jobs are skipped, failed ones rerun, and earlier cost still counts.
- `bench.scorer --check` fails if committed results differ from what the recorded runs produce (AC-9).

Benchmark retrieval adapters must return one sentence per line and set `benchmark_doc_id` (see `retrieval/base.py`), so cited evidence carries the page and sentence IDs that the FEVER score needs.
