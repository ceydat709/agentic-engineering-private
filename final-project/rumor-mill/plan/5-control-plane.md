# Part 5: The control plane (L4), Dec 2-11

Brief: *"You built one agent that can do one job. What has to exist for ten of them to do it, without
you watching?"* The final project asks for a control plane that runs our job through at least two kinds of
worker (the harness we built and one production harness) and owns dispatch and queueing, worker
lifecycle (start, watch, kill, resume), shared state and artifacts, an independent verification gate at
fan-in, a cost ledger, and a human escalation path. Our original spec put concurrency and resume out of
scope (it was written from the blank course templates, before we had the brief); this part closes that gap. See
[docs/RUBRIC.md](../docs/RUBRIC.md) for where each requirement is met.

## Coordination shape: redundant workers arbitrated by a gate

Each claim goes to two independent workers of different kinds. A code gate verifies each result
against the documents that worker's tools actually retrieved, accepts only when both pass and agree,
and sends everything else to a person. Why this shape, from our own data:

- A single verdict is not trustworthy on hard claims: Rumor Mill B4 is right on 52% of the AVeriTeC test
  claims, and its own adjudicator was the main failure point before the guard.
- Disagreement is informative: on the test claims, when B4's two investigators disagreed, the final
  verdict was right 6 of 9 times; agreement among same-model agents was *not* a safe signal (they agreed on
  41 and were wrong together on 22). A second,
  structurally different worker (different harness, single agent, its own search path) is the cheapest
  independent check we can add under the one-model rule.
- Verification must not be another model: the gate is code (quote matching against retrieved text),
  the same principle as AC-3.

Parallel split work does not fit (one claim is one indivisible job), and a specialist pipeline is what
Rumor Mill already is inside one worker.

## What exists (Dec 2)

| Requirement | Where | Tests |
|---|---|---|
| Two worker kinds | `control/workers.py` (Rumor Mill, B4), `control/production.py` (OpenAI Agents SDK) | `test_control_plane.py` |
| Dispatch and queueing | `control/plane.py`: persistent SQLite queue, priority, concurrency limit | concurrency + priority test |
| Lifecycle: start, watch, kill, resume | heartbeats; kill from any process; `recover()` + `resume()` reuse finished workers | SIGKILL-and-resume test |
| Shared state and artifacts | `control/db.py`: jobs, worker runs, artifacts saved by tool code only | gate tests |
| Verification gate at fan-in | `control/gate.py`: verdict present, citations required, every quote found in retrieved text, labels agree, no review flags | 5 gate tests |
| Cost ledger | every worker run charged (failed ones too); budget stop before each job | budget test |
| Human escalation | review queue: CLI `reviews` / `resolve`, API `/api/control/reviews`, "Two-worker check" page | API + browser tests |
| Least agency (production worker) | exactly two tools, code-enforced limits, fenced retrieved text, tracing off | least-agency + injection tests |

## Evaluation (rules fixed Dec 2, before any control-plane run)

Script: `bench/run_control_eval.sh` (`bench/control_eval.py`). Claims: the frozen test split.
The Rumor Mill worker replays the recorded B4 test runs (no new spend; its citations are re-opened
and re-verified by the gate). The Agents SDK worker runs live, prompt `sdk-v1`, untuned: it was never
run on dev or test claims before this evaluation.

Reported, per dataset (no significance claim unless stated):
1. Accuracy of each worker alone.
2. **Control plane:** share of claims auto-accepted, accuracy on auto-accepted claims, number escalated
   and why, and each worker's accuracy on the escalated claims (is the gate escalating the hard cases?).
3. A no-human fallback (accepted label, else Rumor Mill's), to show what the gate costs without a person.
4. **Reliability:** B4 and the SDK worker 3 times on the first 20 test claims; pass^1, pass^3 and
   same-answer rate for each worker and for the control plane's decision.
5. Cost per claim.

Success is not required: if auto-accepted accuracy is no better than Rumor Mill alone, that is the finding
(and the calibration result above predicts it is possible, since both workers share a model).

Budget: AVeriTeC step 1 ~$0.75, reliability ~$2.30; FEVER step 1 ~$0.35 (machine with the FEVER index).

**Deviation, recorded after the first results (Dec 2):** item 4's control-plane "decision" row scored every
escalation as wrong, so it always equalled the auto-accepted row. It was replaced by "never wrong on its own"
(a run counts if the plane was right or asked a person); its same-answer column is the pre-registered
decision consistency. Nothing else changed; the first, broken run (missing package) is episode E8.

## Results (AVeriTeC, Dec 2; spend about $2.05)

`bench/results/control/averitec/`. Auto-accepted 30 / 50 claims, 17 right (57%); Rumor Mill alone 26 / 50
(52%), SDK alone 24 / 50 (48%) at a quarter of the cost; 20 escalated (13 disagreements, 7 failed quotes),
Rumor Mill right on 9 of them. Reliability over 3 runs of 20 claims: pass^3 Rumor Mill 0.55, SDK 0.45, control
plane right-and-auto-accepted 0.25, never wrong on its own 0.75. No difference is significant at this n.
Analysis: [docs/RESULTS_AND_LIMITS.md](../docs/RESULTS_AND_LIMITS.md).

## Results (FEVER, Dec 3)

`bench/results/control/fever/` (spend shared with the FEVER test half, about $4.84 in all). Auto-accepted
37 / 50 claims, 30 right (81%); Rumor Mill alone 35 / 50 (70%), SDK alone 36 / 50 (72%) at about a fifteenth
of the cost; 13 escalated (12 disagreements, 1 failed quote), Rumor Mill right on 5 of them, SDK on 6.
Reliability over 3 runs of 20 claims: pass^3 Rumor Mill 0.70, SDK 0.60, control plane right-and-auto-accepted
0.45, never wrong on its own 0.85. No significance test was run; the direction matches AVeriTeC and the gap
is larger on FEVER's cleaner claims.

## Left

- [x] Run `DATASETS=averitec bash bench/run_control_eval.sh`; commit `bench/results/control/`.
- [x] FEVER: the test half (`DATASETS=fever bash bench/run_final.sh`) and then the control eval, on the FEVER-index machine (Dec 3).
- [x] `npm run e2e` on a Mac (includes the new control-plane browser test): Jenna, Dec 3.
- [ ] Each person writes their individual reflection (`docs/reflections/<name>.md`): Jenna and Nicole done; Ceyda rewrites her draft.
- [x] AC-11 keyless walkthrough (Jenna, Dec 2). [ ] Real-key walkthrough and demo rehearsal (before the Dec 4 demo).
