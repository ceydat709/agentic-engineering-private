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

## Shared contracts

- `backend/rumor_mill/events.py`: event envelope, event types, payloads, and how each event maps onto the graph.
- `backend/rumor_mill/schemas.py`: records and agent outputs.
- `backend/rumor_mill/retrieval/base.py`: the `RetrievalAdapter` interface real adapters implement.
- `backend/tests/fixtures/sample_run.jsonl`: a complete recorded run. Regenerate with `python -m tests.fixtures.make_sample_run` from `backend/`.
