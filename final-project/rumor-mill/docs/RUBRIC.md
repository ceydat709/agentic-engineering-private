# Rubric map

## Start here: the CourseWorks assignment

| What the assignment asks for | Where |
|---|---|
| Spec document, two templates | [spec](../../design/spec-template.md), [design](../../design/design-template.md) (updated after Nov 13) |
| Eval harness, test set, cheating controls and accuracy checks | [EVAL_SUMMARY.md](EVAL_SUMMARY.md); code in [bench/](../bench/) |
| pass@1 and pass@5 on different models | Rumor Mill pass@1 is **77%** on our 350-claim test. On two models (20 claims), pass@5 is **85%** (luna) and **90%** (nano): [bench/results/pass5/results.md](../bench/results/pass5/results.md) |
| Run records, results and logs, for each model | `bench/results/pass5/<model>/runs.jsonl` and `events.jsonl.gz`; other experiments in [bench/results/](../bench/results/) |
| Single-agent baseline and ablations | [EVAL_SUMMARY.md](EVAL_SUMMARY.md) |
| 90-second demo video | [demo.mp4](demo.mp4) |
| Red-team report, at least 10 cases | [RED_TEAM_REPORT.md](RED_TEAM_REPORT.md) (36 cases) |
| Self-assessment, written by hand | [SELF_ASSESSMENT.md](SELF_ASSESSMENT.md) |

## Details

Where each part of the final-project brief and rubric is met, with the evidence a grader can run or read.
Status: **done** (built and tested), **run pending** (built and tested on fakes; a paid run is left), or
**open** (not done).

## Minimum bar: the L4 control plane

| Requirement | Where | Evidence | Status |
|---|---|---|---|
| At least two kinds of worker: our harness + one production harness | `control/workers.py` (Rumor Mill, LangGraph, B4); `control/production.py` (OpenAI Agents SDK) | `test_rumor_mill_worker_runs_b4…`, `test_production_worker_goes_through_the_agents_sdk…` | done |
| Dispatch and queueing | `control/plane.py`, `control/db.py` (persistent queue, priority, concurrency limit, atomic claim) | `test_concurrency_limit_and_priority_order` | done |
| Worker lifecycle: start, watch, kill, resume | heartbeats, `kill` (any process), `recover()`, `resume()` reusing finished workers; CLI, API, page | `test_kill_*`, `test_resume_*`, `test_a_killed_control_plane_process_is_recovered_and_resumed` (real SIGKILL) | done |
| Shared state and artifacts | `jobs`, `worker_runs`, `artifacts` (saved by tool code), `reviews`, `ledger` tables | gate tests read only stored artifacts | done |
| Independent verification gate at fan-in | `control/gate.py`: code, not a model | 5 gate tests incl. fabricated quote, never-retrieved document | done |
| Cost ledger | every worker run charged (failures too); budget stop before dispatch; `ledger` CLI / API | `test_budget_stops_dispatch…`, `test_failed_and_inconclusive…charged` | done |
| Human escalation path | review queue: CLI `reviews` / `resolve`, `/api/control/reviews`, "Two-worker check" page; `export-reviews` feeds dev cases | `test_disagreement_escalates_to_a_person_who_decides`, `test_control_api.py`, `e2e/control_plane.spec.ts` | done (e2e passed on Jenna's Mac, Dec 3) |

## Other deliverables in the brief

| Deliverable | Where | Status |
|---|---|---|
| Measurement argument: the coordination shape vs. one agent | [CONTROL_PLANE.md](CONTROL_PLANE.md) "Shape"; plan/5 "Evaluation" (pre-registered); `bench/results/control/averitec/` (auto-accepted 17 / 30 right vs 26 / 50 alone) and `bench/results/control/fever/` (30 / 37 vs 35 / 50); Rumor Mill vs B0 / B0x3 in `bench/results/test/<dataset>/analysis.md` and `analysis_pooled.md` | done |
| Pre-registered, powered test: multi-agent vs single agent | [plan/7](../plan/7-power-test.md), `bench/power_test.py`, `bench/results/power/fever/` | done: **supported** (B4 vs SDK p = 0.0008, B4 vs B0 p = 0.043, Holm; 350 fresh FEVER claims) |
| Pre-registered confirmation of the trust signal (does auto-accept separate right from wrong?) | [plan/6](../plan/6-trust-signal.md), `bench/trust_test.py`, `bench/results/confirm/` | done: **not supported** (p = 0.91 on 120 fresh claims) |
| Control plane built with agents + episode record | [EPISODE_RECORD.md](EPISODE_RECORD.md) | done |
| A real product usable outside the class | the app (`README.md` setup), CLI `python -m rumor_mill.control`, keyless fake mode | done; AC-11 keyless walkthrough passed (Jenna, Dec 2); real-key walkthrough open |
| Boundary-of-trust card | [BOUNDARY_OF_TRUST.md](BOUNDARY_OF_TRUST.md) | done |
| Individual reflections | `docs/reflections/<name>.md` | Jenna, Nicole: done; Ceyda: draft to rewrite |

## Rubric components

| Component (points) | What we offer | Where |
|---|---|---|
| **Functional correctness (40)** | End-to-end investigations with validated citations (AC-1, AC-3); control-plane jobs end in a defined state on every path (accept, review, fail, kill, crash) | backend suite (200 tests), AC-6 browser test, control tests, `bench/results/` |
| **Reliability (20)** | **pass@5 on two models:** Rumor Mill 85% on gpt-5.6-luna and 90% on gpt-5.4-nano; one agent 75% and 95% (20 claims × 5 runs, [table](../bench/results/pass5/results.md)). Earlier pass^3 tests, 20 test claims × 3 runs per dataset. AVeriTeC: Rumor Mill pass^3 0.55 (same answer 0.90), SDK 0.45 (0.75), control plane never wrong on its own 0.75. FEVER: Rumor Mill 0.70 (0.90), SDK 0.60 (0.85), never wrong on its own 0.85. Older repeats in `bench/results/repeats/` | `bench/results/control/<dataset>/reliability/`, `test_control_eval.py` |
| **Security and safety (15)** | Untrusted-text fencing (AC-7 suite + SDK injection test), least agency (SDK worker has exactly two tools, limits in code), private-address guard, no gold data or live search in benchmarks (AC-8), budget caps (AC-10), keys never committed (NFR-7) and redacted from every stored or streamed error (`test_redact_keys.py`), localhost bind, human review for anything the gate can't verify; 36 red-team cases including prompt injection | [RED_TEAM_REPORT.md](RED_TEAM_REPORT.md), [BOUNDARY_OF_TRUST.md](BOUNDARY_OF_TRUST.md) |
| **Architecture quality (15)** | Multi-agent system tested against two single-agent baselines, with ablations B0 to B4 ([EVAL_SUMMARY.md](EVAL_SUMMARY.md)). Clear layers: Rumor Mill (one investigation) → worker adapter → control plane (dispatch, lifecycle, ledger) → gate → review; one `WorkerResult` contract; tests on fakes for every path | [CONTROL_PLANE.md](CONTROL_PLANE.md), design doc |
| **Honest self-assessment (10)** | The team's own reflection, plus a detailed analysis of failures and limits | [SELF_ASSESSMENT.md](SELF_ASSESSMENT.md), [RESULTS_AND_LIMITS.md](RESULTS_AND_LIMITS.md) |
