# Part 7: Multi-agent vs single agent, powered (pre-registered)

Written Dec 3, 2026, evening, **before any run on the power split**. Committed and pushed before
`bench/run_power.sh` starts; the commit time is the registration time. Nothing below changes after
results; any deviation gets its own dated note.

## Why this test

Every accuracy comparison so far was underpowered. The project's core claim, that the multi-agent
harness beats a single agent, has leaned the same way each time without reaching significance:
- Rumor Mill (B4) vs the Agents SDK agent, all 220 claims with both: B4 right where the SDK was wrong
  on 31 claims, the reverse on 17 (test split 11 vs 10; confirm split 20 vs 7).
- B3 vs B0 on the 100 test claims: 13 vs 8 (p = 0.38).

These effect sizes come from the data that suggested the test, so they are probably optimistic
(plan/6's effect did not replicate). This test is sized to detect a 2 : 1 win ratio among
disagreeing claims with about 80% power; a smaller true effect may still come out null.

## Hypotheses

- **H1:** Rumor Mill (B4) is right on more claims than the single Agents SDK agent.
- **H2:** Rumor Mill (B4) is right on more claims than B0 (one agent, same model and tools).

## System (frozen)

As in plans 5 and 6, at commit `98b1aee`: B4 (prompts v3.1, consensus guard), B0, the Agents SDK
worker, `gpt-5.6-luna` for all. No prompt, worker or gate change. Code added here: the `power` split
in `make_samples`, `bench/run_power.sh`, `bench/power_test.py` and their tests.

## Data

A new **power** split: 350 FEVER claims (117 / 117 / 116 by label; seed 4995), drawn by
`bench.make_samples --power 350` **after** every frozen split including plan/6's confirm split. The
sampler regenerates all earlier splits byte for byte before writing; a test checks no overlap.
FEVER only: about 20,000 unused claims and a local index; AVeriTeC costs twice as much per claim.

## Procedure

`bash bench/run_power.sh`, one batch, no additions. Paid with a team member's own OpenAI key
(the course allocation is spent); same model and prices.
1. B4 and B0 on all 350 claims, cap $13.00 (expected about $9.80).
2. Control plane on the same claims (B4 replayed, SDK agent live), cap $0.90 (expected about $0.55).
3. `bench.power_test`.

If a cap stops runs early, we analyse what finished (claims missing a system count as that system
wrong, as below) and report the shortfall; no top-up.

## Analysis (fixed now)

- One-sided exact McNemar test for each hypothesis (binomial on claims where exactly one of the
  two systems is right). Holm correction across H1 and H2 at family-wise alpha 0.05.
- Repeat 1 only. A run with no verdict, a failed run, or a missing run counts as wrong. Gold labels
  mapped as in `bench/scorer.py` (FEVER: conflicting maps to NOT ENOUGH INFO).
- Descriptive only: accuracy of each system, per-label confusion, cost per claim, and the
  control-plane table (auto-accept rate and accuracy) from `control_eval`.

## Reporting

Whatever the result: `bench/results/power/fever/`, SELF_ASSESSMENT.md, RUBRIC.md and PLAN.md, with
counts and p-values. A null result is reported as a null result.

## Results

(Filled in after the run, below this line, without editing anything above.)
