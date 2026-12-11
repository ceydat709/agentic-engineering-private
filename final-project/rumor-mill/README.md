# Rumor Mill

Multi-agent fact-checking with a live, inspectable evidence graph. Plan: [PLAN.md](PLAN.md).

**Grading this project?** Start at [docs/RUBRIC.md](docs/RUBRIC.md), which links each part of the assignment.

## Requirements

Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+ (frontend), and Google Chrome (the browser test uses the installed Chrome; Playwright downloads no browser).

## Backend setup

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

Open http://127.0.0.1:5173. The Vite dev server proxies `/api` to the backend. **Sample run** plays the recorded fixture without a backend.

Frontend tests, from `frontend/`:
- `npm test`: unit tests, including a check that the frontend graph builder matches the backend's on the fixture.
- `npm run e2e`: the AC-6 browser test. It starts its own backend (port 8001) and frontend (port 5174) with a throwaway database, runs a live investigation, cuts the stream mid-run, and checks the live, saved, and reopened graphs are identical.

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
| `RUMOR_MILL_USER_AGENT` | User-Agent for fetching web pages. Wikipedia refuses clients without a contact URL or email in it ([policy](https://w.wiki/4wJS)), so the default carries the team repo URL | `RumorMill/0.1 (https://github.com/ceydat709/agentic-engineering-private)` |
| `RUMOR_MILL_MODEL` | model for `openai` runs | `gpt-5.6-luna` |
| `RUMOR_MILL_CONFIG` | config for app investigations (`B0`–`B5`); `B4` is the one tested in plan/7 and used for the demo | `B3` |
| `RUMOR_MILL_PRICE_INPUT_PER_MTOK`, `RUMOR_MILL_PRICE_OUTPUT_PER_MTOK` | USD per million tokens, for spend caps | unset |
| `RUMOR_MILL_FEVER_DB` | FEVER index path | `data/fever/fever.sqlite` |
| `RUMOR_MILL_AVERITEC_STORE` | AVeriTeC knowledge store folder (one `<claim_id>.json` per claim) | `data/averitec/knowledge_store/dev` |

Prices for `gpt-5.6-luna`: `RUMOR_MILL_PRICE_INPUT_PER_MTOK=0.20` and `RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=1.20`. Keep keys out of files where you can: the course asks that the class key be read into the shell without echoing it, for example

```bash
read -rs "OPENAI_API_KEY?OpenAI key: " && export OPENAI_API_KEY
```

That's zsh (the macOS default); in bash it's `read -rsp "OpenAI key: " OPENAI_API_KEY && export OPENAI_API_KEY`.

then start the backend from that same shell. To check the model path on one claim before anything else: `backend/.venv/bin/python backend/scripts/try_real.py` (add `--web` to use live search).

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

## Control plane (two-worker check)

Each claim can run as a **job** through two kinds of worker, Rumor Mill (config B4) and a single agent on the
OpenAI Agents SDK; a code gate accepts the verdict only when both workers' quotes are found in what their tools
retrieved and their labels agree, and sends everything else to a person. Design:
[docs/CONTROL_PLANE.md](docs/CONTROL_PLANE.md). Trust card: [docs/BOUNDARY_OF_TRUST.md](docs/BOUNDARY_OF_TRUST.md).
Rubric map: [docs/RUBRIC.md](docs/RUBRIC.md).

**In the app:** it starts with the backend; click **Two-worker check** in the header to submit a claim, watch
the jobs, kill or resume one, and resolve reviews. Keyless by default (scripted workers).

**From the command line** (from `backend/`; state in `rumor_mill_control.sqlite`, gitignored):

```bash
.venv/bin/python -m rumor_mill.control submit --claim "The Great Wall of China is visible from space."
.venv/bin/python -m rumor_mill.control run --llm fake --retrieval fake      # dispatch until the queue is empty
.venv/bin/python -m rumor_mill.control status                               # or: watch
.venv/bin/python -m rumor_mill.control reviews
.venv/bin/python -m rumor_mill.control resolve JOB_ID --label refuted --reviewer NAME --note "why"
.venv/bin/python -m rumor_mill.control kill JOB_ID                          # from any terminal
.venv/bin/python -m rumor_mill.control resume JOB_ID
.venv/bin/python -m rumor_mill.control ledger
.venv/bin/python -m rumor_mill.control export-reviews --out cases.jsonl     # reviews -> labelled dev cases
```

Real models: `run --llm openai --retrieval web --budget-usd 1` (the budget is required) with the key and
prices loaded as above.

| Env var | Values | Default |
|---|---|---|
| `RUMOR_MILL_CONTROL` | `1`, `0`: run the control plane inside the app | `1` |
| `RUMOR_MILL_CONTROL_DB` | SQLite URL for jobs, artifacts, ledger, reviews | next to `RUMOR_MILL_DB`, `*_control.sqlite` |
| `RUMOR_MILL_CONTROL_BUDGET_USD` | stop starting jobs past this spend | `3.0` with `openai` |
| `RUMOR_MILL_CONTROL_CONFIG` | Rumor Mill worker config | `B4` |

| Endpoint | Purpose |
|---|---|
| `POST /api/control/jobs` `{"claim": "..."}`, `GET /api/control/jobs` | Submit; list with status and spend |
| `GET /api/control/jobs/{id}` | Worker results with verified quotes, gate decision, review |
| `POST /api/control/jobs/{id}/kill`, `/resume` | Lifecycle (`409` when not allowed) |
| `GET /api/control/reviews`, `POST /api/control/reviews/{id}` | Open reviews; resolve with label, reviewer, note |
| `GET /api/control/ledger` | Spend per worker kind |

**Evaluation** (rules fixed before any run in [plan/5](plan/5-control-plane.md)): `bench/run_control_eval.sh`
runs both workers on the frozen test claims (the Rumor Mill worker replays the recorded B4 runs, the SDK
worker runs live) and then the pass^k reliability repeats; results land in `bench/results/control/<dataset>/`.

```bash
DATASETS=averitec bash bench/run_control_eval.sh     # ~$3; needs the OpenAI key loaded
backend/.venv/bin/python -m bench.control_eval --check --dataset averitec --claims bench/samples/averitec_test_claims.jsonl \
  --gold bench/samples/averitec_test_gold.jsonl --replay bench/results/test/averitec/runs.jsonl --out bench/results/control/averitec
```

## Benchmark

Run from `final-project/rumor-mill/`. Claims files have no labels; gold labels live in a separate file that only the scorer reads.

### Data (once per machine; everything lands in the gitignored `data/`)

```bash
mkdir -p data/fever data/averitec
curl -L -o data/fever/wiki-pages.zip https://fever.ai/download/fever/wiki-pages.zip
curl -L -o data/fever/shared_task_dev.jsonl https://fever.ai/download/fever/shared_task_dev.jsonl
curl -L -o data/averitec/dev.json https://raw.githubusercontent.com/MichSchli/AVeriTeC/main/data/dev.json
backend/.venv/bin/python -m rumor_mill.retrieval.fever build --zip data/fever/wiki-pages.zip --db data/fever/fever.sqlite
```

The Wikipedia dump is 1.7 GB; the index build takes about 8 minutes and makes a 6.8 GB file. The AVeriTeC knowledge store is public on the Hugging Face *model* repo `chenxwh/AVeriTeC` (linked from fever.ai; no sign-in). The full dev store is an 11.5 GB zip, but the benchmark only needs the sampled claims:

```bash
backend/.venv/bin/python -m bench.fetch_averitec_store
```

That downloads just those claims' files (about 0.7 GB for the 30 sampled claims) into `data/averitec/knowledge_store/dev/<claim_id>.json`, checking each file's checksum. Run it again after changing the samples.

### Samples

The frozen samples in `bench/samples/` (`<dataset>_<split>_claims.jsonl` and `_gold.jsonl`: 10 dev and 20 held-out claims per dataset) come from `bench.make_samples` with seed 4995. Regenerating with the same seed and data gives the same files. Once the AVeriTeC store is in place, add `--averitec-store <folder>` so only claims with a store file are sampled.

### Running

```bash
backend/.venv/bin/python -m bench.harness --claims bench/samples/example_claims.jsonl --split dev --out bench/runs/example --repeats 2
backend/.venv/bin/python -m bench.scorer --runs bench/runs/example/runs.jsonl --gold bench/samples/example_gold.jsonl --out bench/results/example
# a real FEVER pass on the dev sample (fake model): --retrieval fever
backend/.venv/bin/python -m bench.harness --claims bench/samples/fever_dev_claims.jsonl --split dev --out bench/runs/fever-dev-fake --retrieval fever
```

- `--configs B0 B1 B2 B3`, `--retrieval fake|fever|averitec` (never `web`), `--llm fake|openai`, `--concurrency N`, `--repeats N`.
- `--cap-usd` is required with `--llm openai`; the harness stops starting work `--safety-margin-usd` (default $0.25) below it. Prices come from `--price-in/--price-out` or the `RUMOR_MILL_PRICE_*` env vars.
- Each finished run is appended to `runs.jsonl` immediately. Rerunning the same command resumes: finished jobs are skipped, failed ones rerun, and earlier cost still counts.
- `bench.scorer --check` fails if committed results differ from what the recorded runs produce (AC-9).
- The AVeriTeC score uses NLTK METEOR (`nltk`, `scipy`, in the `dev` extras); NLTK downloads its `punkt_tab` and `wordnet` data on first use. `bench.check_averitec_formats` shows how the evidence format affects that score.

Benchmark retrieval adapters must return one sentence per line and set `benchmark_doc_id` (see `retrieval/base.py`), so cited evidence carries the page and sentence IDs that the FEVER score needs.
