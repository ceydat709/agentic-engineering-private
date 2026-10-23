# Studio 06 Run Instructions

**Team:** gigglers-jnc

## Setup

Run from this folder (`studio/studio-06/submission/gigglers-jnc/`) with Python 3.12:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Save the class OpenAI key once, outside the repo, at a hidden prompt:

```bash
mkdir -p ~/.config/agentic && read -rsp 'Class OpenAI API key: ' k && printf %s "$k" > ~/.config/agentic/openai_key && chmod 600 ~/.config/agentic/openai_key && unset k
```

The code reads the key only from `OPENAI_API_KEY`. Load it into the environment before running:

```bash
export OPENAI_API_KEY="$(cat ~/.config/agentic/openai_key)"
```

Both modes use the same model, `gpt-5.6-luna`, and the same search tool, OpenAI's built-in `web_search` (Responses API). Each run writes the report to `reports/<mode>/<task>.md` and a compact trace (agent start/end times, tokens, search counts; no prompts or outputs) to `traces/<mode>/<task>.json`.

## Run the single-agent version

```bash
.venv/bin/python run.py --mode single --task all    # or --task 99 | 93 | 100
```

[single_agent.py](single_agent.py) runs **one agent** (`single`) with the same model, `gpt-5.6-luna`, and the same search tool, OpenAI's built-in `web_search`. It gets the task prompt unchanged, searches as many times as it needs within one Responses API call, and writes the full cited markdown report itself, with no planner, sub-agents, or delegation. Its trace has one `start` and one `end` event, plus token usage and search count.

## Run the multi-agent version

```bash
.venv/bin/python run.py --mode multi --task all    # or --task 99 | 93 | 100
```

[multi_agent.py](multi_agent.py) runs three roles:

1. **Planner** (no tools) splits the task prompt into exactly 6 sub-questions, returned as structured JSON.
2. **6 researchers** (`researcher-1` to `researcher-6`) start together with `asyncio.gather`. Each one is its own Responses API call with `web_search`, and each returns bullet-point findings with source URLs. If one fails, its error is recorded in the trace and the others continue.
3. **Writer** (no tools) receives the original prompt plus all findings and writes the final cited markdown report.

The trace shows all six researcher `start` events before the first researcher `end`. That is the evidence the sub-agents search in parallel ([EVIDENCE.md](EVIDENCE.md)).

## Evaluate the reports

Follow [the evaluation procedure](../../instruction/EVALUATION.md) from the course repository root.
