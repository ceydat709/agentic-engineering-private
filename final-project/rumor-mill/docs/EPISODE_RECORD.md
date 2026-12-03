# Episode record: building the control plane with agents

The control plane (`backend/rumor_mill/control/`), its tests, the review page, the evaluation scripts and
these documents were written by a coding agent (Claude, in a Cowork session) directed by Ceyda. The agent
worked in a VM with a copy of the repository and could edit, run tests and commit; it could **not** push,
call the OpenAI API with our key, or run anything on the FEVER-index machine. A person did each of those.

Each episode: what the agent was given, what went wrong or needed a person, the correction, and how the
harness (tests, scripts, docs, rules in the repo) now keeps the lesson so it doesn't depend on anyone
remembering it.

## E1. The brief vs. our spec (scope)

- **Given:** "make sure we meet every rubric line." The agent first worked from `design/spec-template.md`,
  which lists concurrency and resume as out of scope.
- **Human correction:** Ceyda shared the final-project brief and Lecture 07: the minimum bar is an L4 control
  plane (two worker kinds, dispatch, lifecycle, gate, ledger, escalation). The agent had been polishing the
  wrong target.
- **Preserved by:** [plan/5-control-plane.md](../plan/5-control-plane.md) (requirement → file → test table),
  [RUBRIC.md](RUBRIC.md), and a scope-change section in the spec, so the gap and its fix are on record.

## E2. "Is it improving?" and the AVeriTeC score claim

- **Given:** report whether the v3 prompts improved Rumor Mill.
- **What went wrong:** progress reports leaned on dev-claim numbers and early partial runs, and one claim
  about the AVeriTeC score had to be corrected. Ceyda pushed back ("I want to see true results"). On the
  frozen test split the B3 → B4 change was 1 claim gained, 2 lost (p = 1.0): no improvement.
- **Preserved by:** pre-registration. Rules for each experiment are committed before results exist
  (commits `76eab30`, plan/5 "Evaluation"), `bench/analyze.py` regenerates every table from run records,
  and `bench.scorer --check` / `control_eval --check` fail if a committed table drifts from the records.

## E3. v3 prompts over-hedged

- **Given:** make the Skeptic search differently so investigators share fewer mistakes.
- **What went wrong:** v3 agents moved decisive answers to "conflicting / insufficient" on dev claims.
- **Correction:** v3.1, "a hedge needs a reason," tuned on a separate dev2 split; B4 frozen after that.
- **Preserved by:** `PROMPT_VERSION` recorded per run, frozen B4 config, dev / dev2 / test splits kept apart
  by `make_samples.py`.

## E4. Editing a script while it ran

- **What went wrong:** the agent edited `bench/run_final.sh` while Ceyda's terminal was running it; bash read
  the changed file mid-run and hit a syntax error after the paid runs finished.
- **Correction:** scoring re-run from the saved records (no runs lost).
- **Preserved by:** run scripts are resumable from `runs.jsonl` (finished runs are skipped), and scoring is a
  separate step that only reads records. The lesson is also in this record for the next agent.

## E5. Stale file copies

- **What went wrong:** copying files from the agent's workspace to the laptop twice wrote an older version
  (`db.py` without `artifact_meta`, `gate.py` with an old message). Tests caught the first one.
- **Correction:** every copy is now followed by a grep for a marker string from the new version and a test run.
- **Preserved by:** the test suite (an API or gate mismatch fails `test_control_*`), not by memory.

## E6. Things only a person could do

- NLTK data download for the AVeriTeC scorer was blocked in the agent's VM; Ceyda ran the check on her Mac.
- Real-model runs: keys stay in Ceyda's shell (`read -rs`), never in chat; the agent writes the commands and
  the spend caps (`--budget-usd` is required for `--llm openai`), a person runs them.
- `git push`, and the FEVER runs on the machine that holds the FEVER index.
- **Preserved by:** the CLI refuses real-model runs without a budget; `.gitignore` and NFR-7 keep keys,
  SQLite files, corpora and raw logs out of the repo.

## E7. A test that passed by luck

- **What went wrong:** in the evaluation test, a scripted worker that answers differently per claim and repeat
  stored the answer on itself, shared by concurrent jobs, so scores depended on timing.
- **Correction:** each call builds its own scripted worker (`test_control_eval.py`, commented in place).
- **Preserved by:** the test checks exact per-claim scores and pass^k, so a shared-state regression fails it.

## E8. The first control-plane evaluation run: a missing package

- **What went wrong:** `openai-agents` was added to `pyproject.toml` after Ceyda's environment was installed,
  so the first real run had every Agents SDK job fail at import ($0 spent on it). The gate did its job: it
  accepted nothing and escalated all 50 claims ("failed verification"). But the run script went on, and the
  broken table (plus SQLite `-shm` / `-wal` side files the ignore rules missed) was committed and pushed by a
  `git add && commit && push` line queued after the script.
- **Correction:** removed the results and side files, reinstalled, reran.
- **Preserved by:** `bench/control_eval.py` now refuses to start if the SDK can't be imported (it fired on the
  reliability step of that same run); `.gitignore` covers `*.sqlite-shm`, `*.sqlite-wal`, `*.sqlite-journal`;
  and the rule we now follow: read a results table before committing it, never chain commit after a paid run.

## E9. A key in an error message (found by a person during demo prep)

- **What went wrong:** while choosing demo claims with real keys, Nicole saw that a bad OpenAI key's error,
  which echoes the start and end of the key, was stored as the run's failure reason and shown in the app. No
  automated test had looked for it: every test ran with fake models and no keys.
- **Correction:** one `redact()` applied wherever error text is persisted, streamed or handed to a model (event
  log, run reason, control-plane worker errors, gate reasons, reviews, tool results).
- **Preserved by:** `test_redact_keys.py`, which feeds a real-format OpenAI 401 message through a failing
  investigation and a failing control-plane worker and checks nothing stored or streamed contains it (it fails
  if the store's redaction is removed).

## E10. The "flaky" test was a real race

- **What went wrong:** the AC-5 crash test failed about 1 run in 10, always on a cold start. The agent first
  wrote it off as flaky. It was a bug: SQLAlchemy's `create_all` checks then creates, so two processes opening a
  new database together can both create a table and one crashes with "table already exists".
- **Correction:** `create_tables()` retries that one error (the next pass sees the tables and skips them), used by
  both stores.
- **Preserved by:** `test_store_open_race.py` opens a new database from 8 threads at once, 10 times, for each
  store; it failed every time before the fix.

## What the agent could not do alone

Choose what "done" meant (E1), decide when a result was real (E2), run anything that costs money or needs
the team's machines (E6), and push. The control plane itself encodes the same split: the system acts alone
only inside checks that code can verify, and a named person decides the rest.
