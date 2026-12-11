# Studio 09 — gigglers-jnc

This adapter runs our Studio 06 planner → six parallel OpenAI web-search
researchers → writer in Harbor 0.25.0. It uses OpenAI only; no Tavily key is needed.

## Source and changes

Runtime source was copied from Studio 06 at repository commit
`02443d8d806cbda9f0f97009957bb49cd34fef5e`.
`system/multi_agent.py` is unchanged. `system/common.py` reads `STUDIO09_MODEL` instead of hardcoding the model
and removes the unused fixed-task loader, whose repository-depth assumption
fails when imported from `/installed-agent/`. The new `system/run.py`
accepts arbitrary Harbor questions rather than Studio 06's fixed task IDs.
All eight calls (planner, six researchers, writer) use the model passed by `-m`.
No answer keys or course task datasets are needed by the system.

`agent.py` extends `BaseInstalledAgent`, uploads exactly four allowlisted runtime
files to `/installed-agent/`, installs their requirements, and invokes the CLI.
It writes `/app/answer.md` and `/app/usage.json` and reports token counts to Harbor.
The original writer prompt produces inline URLs and a final References list.
We do not generate the optional tool trace: the Studio 06 trace lacks tool
inputs and result excerpts. The fixed judge consequently marks tool efficiency
unscored with its default 0.5. The judge, prompt, rubric, and task template are
unmodified copies of the course kit.

## Setup

Run from this submission folder. Python 3.12, Docker with Docker Compose,
and a running Docker daemon are required for real trials.

```bash
cd /Users/jennacai/Documents/agentic-engineering-private/studio/studio-09/submission/gigglers-jnc
export TEAM=gigglers-jnc
uv venv --python 3.12
source .venv/bin/activate
uv pip install harbor==0.25.0 -r requirements.txt
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
harbor --version
docker compose version
docker info
```

On this machine the ignored `.venv` already contains Harbor 0.25.0 and Python
3.12.2. Use it without recreating it: `source .venv/bin/activate`.

Obtain human approval for the agent model before paid execution. The original
Studio 06 model is `gpt-5.6-luna`; the fixed course judge is `gpt-5.5`.
Load a fresh class key privately in Bash; never paste a key into source or Git:

```bash
read -rsp 'OpenAI API key: ' OPENAI_API_KEY; printf '\n'
export OPENAI_API_KEY
```

## Offline validation

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True python -m unittest discover -s tests -v
python system/run.py --help
```

The four tests check sandbox-depth imports, the upload allowlist and shell quoting, all eight workflow
calls with six search-enabled researchers and shared model selection, output and
usage files, and empty-answer failure. They use fake API responses and do not
constitute a Harbor/Docker trial or grading evidence.

## Setup-only smoke trial

After Docker setup and model approval, generate separate sample tasks. Course
samples are not submission questions and must not enter final evaluation evidence.
The generator requires a fresh output directory on each invocation.

```bash
# tasks-sample was already generated locally; run this only on a fresh checkout.
python make_tasks.py questions.example.jsonl --output tasks-sample --team "$TEAM"
export MODEL=gpt-5.6-luna
harbor run -p tasks-sample -a agent:TeamAgent -m "$MODEL" \
  -e docker -k 1 -n 1 -r 0 -o jobs --job-name adapter-smoke-v2 \
  --agent-env 'OPENAI_API_KEY=${OPENAI_API_KEY}' \
  --verifier-env 'OPENAI_API_KEY=${OPENAI_API_KEY}'
```

This runs one attempt for each of the two sample questions. Choose a new job
name on reruns. Inspect each trial's `result.json`, `verifier/judge.json`,
`verifier/reward.txt`, and `artifacts/app/answer.md`.
A completed incorrect answer is an evaluation failure; an exception or missing
judge reward is an execution error and must be diagnosed.

## Final evaluation (Person C, after Person B finishes questions/checks)

Person B writes exactly q01–q10 to `questions.jsonl` and generates `tasks/`.
Freeze questions, tasks, runtime source, and models before the final job.

```bash
python make_tasks.py questions.jsonl --output tasks --team "$TEAM"
harbor run -p tasks -a agent:TeamAgent -m "$MODEL" \
  -e docker -k 5 -n 2 -r 0 -o jobs --job-name studio06-eval \
  --agent-env 'OPENAI_API_KEY=${OPENAI_API_KEY}' \
  --verifier-env 'OPENAI_API_KEY=${OPENAI_API_KEY}'
python metrics.py jobs/studio06-eval --questions questions.jsonl \
  --output eval/results.json --team "$TEAM"
```

Keep the single-quoted environment references so job configurations store
references rather than literal keys. The full run creates up to 12 concurrent
researchers because each of two concurrent trials runs six researchers.
The course timeout and all system prompts remain unchanged; a Docker trial is
still required to determine whether this workflow fits that timeout.

Use the course kit README for the oracle/wrong-answer commands and evidence
copy procedures. Retain job metadata and trial verifier/results files; never
commit raw `jobs/`, generated `tasks*/`, agent logs, or answer artifacts.

## Validation status

On 2026-11-14 (America/New_York), the authorized smoke test completed with
OpenAI `gpt-5.6-luna` for every agent role and the unchanged course judge
(requested `gpt-5.5`; API response model `gpt-5.5-2026-04-23`).
Docker Desktop 4.99.0, Docker Engine 29.9.3, Compose v5.7.0, and Harbor 0.25.0
were used. `adapter-smoke-v2` completed both sample trials with reward 1,
zero execution errors, in 2 minutes 49 seconds.

- `q01__kY9Pp7v`: reward 1.
- `q02__3d4nE4m`: reward 1.
- Curated setup evidence: `eval/smoke/` (job metadata, trial results/verifiers).
- Raw answers and usage remain local in ignored `jobs/adapter-smoke-v2/`.
- Four offline regression/contract tests pass.

The initial `adapter-smoke` exposed an unused fixed-task loader that assumed
repository directory depth; it failed before agent API calls. We removed it
from the copied runtime and added a regression test. Only v2 validates the
adapter. No course-owned source, system prompts, judge, or rubric was changed.

The supplied project's existing local key was passed through environment
variables, with references retained in saved configurations. No ChatGPT
subscription or interactive ChatGPT session was used for research/judging.

`eval/smoke/` uses course sample questions and is setup evidence only. It must
not be copied into `eval/job/` or included in the final 10-question metrics.
Checkpoint 1.1 still needs a trial from C's final job, and B owns grader checks
on the team's original questions. The final 50-trial evaluation is not run.

## Part 2: original questions and grader check

`questions.jsonl` holds our 10 original questions (`q01`–`q10`), written
and source-verified on 2026-11-14. They are independent of the course samples
used in `eval/smoke/`. SHA-256 of the file:
`f5616c912a58faec43e3f5c392b94ece603299118fa4a77ca877950b4ef7dc9c`.

Tasks were generated with the copied, unmodified kit generator into a fresh,
Git-ignored directory:

```bash
python make_tasks.py questions.jsonl --output tasks --team gigglers-jnc
```

Grader check (one attempt per question; judge key only, no agent model):

```bash
harbor run -p tasks -a oracle -e docker -n 2 -k 1 -r 0 \
  -o jobs --job-name oracle-check \
  --verifier-env 'OPENAI_API_KEY=${OPENAI_API_KEY}'
harbor run -p tasks -a example_agent.wrong:WrongAnswerAgent -e docker -n 2 -k 1 -r 0 \
  -o jobs --job-name wrong-check \
  --verifier-env 'OPENAI_API_KEY=${OPENAI_API_KEY}'
```

Every oracle trial should get reward 1 and every wrong-answer trial reward 0.
One question's two trials are kept in `eval/oracle/pass/` and
`eval/oracle/fail/` (each with `result.json` and `verifier/`).

Grader-check results (2026-11-14, Harbor 0.25.0, Docker Desktop on macOS;
judge requested `gpt-5.5`, API response model `gpt-5.5-2026-04-23`):

- `oracle-check` (job `1031f954-9b74-47a6-8a54-d0f764cf3369`): 10/10 trials
  reward 1, 0 errored trials.
- `wrong-check` (job `664aad42-e51e-4e74-9534-f0ce677f8e16`): 10/10 trials
  reward 0, 0 errored trials.
- Every `judge.json` has `status: ok`, five scores in [0, 1], a reason, and
  the course rubric hash (`bffaa87ee18d…`, identical to the kit's
  `rubric.md`). Each verdict equals its reward.
- Preserved evidence for q01: `eval/oracle/pass/q01__H8yTbrh/` (reward 1)
  and `eval/oracle/fail/q01__PGycKfG/` (reward 0).

The job configurations store `${OPENAI_API_KEY}` references, not key values.
Raw `jobs/` stay local and ignored.

## Part 3: final evaluation

Inputs were frozen before the run: `questions.jsonl` SHA-256 `f5616c91…dc9c`
(unchanged); every `tasks/qNN/tests/answer.json` equals its row; `agent.py`,
`system/`, the task template, judge and rubric (`bffaa87e…`) are byte-identical
to Part 2 and the course kit. `tasks/` was regenerated into a fresh,
Git-ignored folder on this checkout with the Part 2 command. The human approved
agent `gpt-5.6-luna` and judge `gpt-5.5` before the paid run.

Final run (2026-11-15, Harbor 0.25.0, Docker Engine 29.9.3, Compose v5.7.0,
macOS arm64), executed once:

```bash
MODEL=gpt-5.6-luna
harbor run -p tasks -a agent:TeamAgent -m "$MODEL" \
  -e docker -k 5 -n 2 -r 0 -o jobs --job-name studio06-eval \
  --agent-env 'OPENAI_API_KEY=${OPENAI_API_KEY}' \
  --verifier-env 'OPENAI_API_KEY=${OPENAI_API_KEY}'
python metrics.py jobs/studio06-eval --questions questions.jsonl \
  --output eval/results.json --team gigglers-jnc
```

- Job `studio06-eval`, ID `4ac8dd29-d6ad-43db-93ed-c05a5581d595`, about 22 minutes.
- 50 trials (5 per question, q01–q10): 50 completed, 0 errored, 0 retries.
- Every `judge.json`: `status: ok`, five scores in [0, 1], a reason, rubric
  hash `bffaa87e…`, verdict equal to `reward.txt`.
- **pass_1 = 1.0 (50/50), pass_5 = 1.0 (10/10)**, rechecked by hand from the
  50 rewards. Harbor mean reward 1.0; Harbor pass@2/4/5 = 1.0 (kept separately).

Evidence:

- `eval/results.json`: metrics, setup (team, agent, model, judge, job ID,
  configuration/questions/rubric hashes), and every run.
- `eval/job/`: the job's `result.json` and `config.json`, plus each of the 50
  trials' `result.json` and `verifier/` (`reward.txt`, `judge.json`,
  `test-stdout.txt`), copied with the kit's commands. Answers, agent logs and
  `artifacts/` stay in the ignored local `jobs/`.
- `eval/hand-labels.jsonl`: human labels beside the judge's verdicts.

`eval/smoke/` remains course-sample setup evidence only and is not part of
these metrics.
