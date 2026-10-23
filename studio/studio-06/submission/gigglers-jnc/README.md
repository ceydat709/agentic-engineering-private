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

The wrapper follows the unchanged [course evaluation procedure](../../instruction/EVALUATION.md).
Run from this submission folder:

```bash
# Free: clone the pinned evaluator and install its dependencies with Python 3.12.
bash eval.sh --team gigglers-jnc --setup-only
# Free: validate all three multi-agent traces and regenerate the evidence.
python3.12 evidence.py --team gigglers-jnc
# PAID: only after all six reports exist and the human approves the command.
bash eval.sh --team gigglers-jnc
# A failed paid evaluation must use a fresh output directory on its next attempt.
bash eval.sh --team gigglers-jnc --output eval/race-02
# Free: verify existing scores and regenerate comparison.csv.
bash eval.sh --team gigglers-jnc --summarize-only
```

`eval.sh` loads the key from `~/.config/agentic/openai_key` only for a paid run,
requires an explicit terminal confirmation, and uses `gpt-5.5` for judging and
`gpt-5.6-luna` for cleaning. The total team budget is $25; check remaining budget
before approving each paid command. The script verifies the pinned evaluator
revision and refuses tracked modifications. Relative output paths are relative
to this folder. It never overwrites an existing evaluation directory.

The course helper verifies three complete scores per mode, including all four
dimensions, before generating `comparison.csv`. Original results stay under
`eval/race-01/{single,multi}/`. Missing scores are errors, never zero scores.
The wrapper does not estimate charges or invent token usage: record usage from
actual evaluator output or the provider usage records after an approved run.

Current handoff: Nicole's three multi-agent reports and traces are available.
Single-agent reports and RACE results are pending. Evidence generation and
setup can be completed independently of the single-agent implementation.
