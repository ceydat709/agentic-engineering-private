# Part 6: Trust-signal confirmation (pre-registered)

Written Dec 3, 2026, evening, **before any confirmation run**. Committed and pushed before
`bench/run_confirm.sh` starts; the commit time is the registration time. Nothing below changes after
results; any deviation gets its own dated note, as in plan/5.

## Why this test

The control plane auto-accepts a claim when both workers (Rumor Mill B4 and the Agents SDK worker)
agree and the gate verifies every quote; otherwise it escalates to a person. On the 100 test claims
(`bench/results/control/`), the Rumor Mill worker was right on 47 / 67 accepted claims (70%) and
14 / 33 escalated ones (42%). That gap was found **after** looking at the results, so it is
exploratory. This part checks it on claims no one has seen.

**What we tried first (Dec 3, exploratory, about $0.01):** whether any rule could make the control
plane, without a person, beat Rumor Mill alone (61 / 100 test claims). None did:

| Rule (on the 100 test claims) | Right | vs B4 alone |
|---|---|---|
| On disagreement, take the SDK worker's label | 60 | +10 / −11 |
| Majority of B4, SDK, B0 | 59 | +5 / −7 |
| Majority of B4, SDK, B3 | 61 | +1 / −1 |
| Majority of B4, SDK and three B0 runs | 58 | +5 / −8 |
| Majority of B4, SDK and B4's two investigators | 58 | +0 / −3 |
| Refutation audit: a model call re-reads the quotes behind each *refuted* verdict | 61 | +2 / −2 |

Every worker shares one model, so their errors coincide; and the remaining errors are about how the
datasets define their labels (e.g. FEVER *NOT ENOUGH INFO* claims whose quotes do look refuting),
which no rule over these workers can see. Citation counts, stances, first-pass splits and SDK
agreement do not separate B4's right and wrong verdicts either. So we test what the control plane is
for: **knowing when not to trust itself.**

## Hypothesis

**H-T:** among claims the control plane auto-accepts, the Rumor Mill worker's verdict is right more
often than among claims it escalates.

## System (frozen)

Exactly the system evaluated in plan/5, no change: B4 (prompts v3.1, consensus guard), the Agents
SDK worker (`control/production.py`), the code gate (`control/gate.py`), `gpt-5.6-luna` for both.
The only code added in this part is sampling (`make_samples --confirm`), the run script and the
test (`bench/trust_test.py`); none of it touches a worker or the gate.

## Data

A new **confirm** split, drawn by `bench.make_samples --confirm 90 30` (seed 4995, stratified by
label) **after** dev, held-out, test and dev2: 90 FEVER claims (30 per label) and 30 AVeriTeC claims
(8 / 8 / 7 / 7). The sampler regenerates every frozen split byte for byte before writing, and
`test_trust_test.py` checks that no claim overlaps any earlier split. Committed with this file.

## Procedure

`bash bench/run_confirm.sh`, one batch, no additions:
1. B4 on all confirm claims (`bench.harness --split confirm`), caps FEVER $2.30, AVeriTeC $1.50.
2. Control plane on the same claims: Rumor Mill replayed from step 1, SDK worker live; caps
   FEVER $0.30, AVeriTeC $0.40. Total cap $4.50 (expected about $3.40).
3. `bench.trust_test` on `bench/results/confirm/{fever,averitec}`.

If a cap stops runs early, we analyse the claims that finished and report the shortfall; we do not
top up with more claims.

## Analysis (fixed now)

- **Primary:** one-sided exact conditional test of H-T, stratified by dataset (sum over datasets of
  "Rumor Mill right among accepted", null distribution = convolution of per-dataset
  hypergeometrics; `bench/trust_test.py`). Significant if p < 0.05.
- Scoring: repeat 1 only; a Rumor Mill run with no verdict counts as wrong; a job that is not
  accepted (needs review or failed) counts as escalated; gold labels mapped as in `bench/scorer.py`.
- **Secondary (descriptive, no claims of significance):** the same test per dataset; accept rate;
  accuracy on accepted claims vs Rumor Mill and SDK alone on all claims; escalation reasons.
- Expected power about 0.95 if the effect is as large as on the test split (simulated). That estimate
  is optimistic: it comes from the data that suggested the test.

## Reporting

Whatever the result, it goes into `bench/results/confirm/`, RESULTS_AND_LIMITS.md and RUBRIC.md the
same night, with the p-value and the counts. A null result is reported as a null result.

## Results

(Filled in after the run, below this line, without editing anything above.)

### Results (Dec 3, afternoon; run exactly as registered; spend $3.50 of the $4.50 cap)

All 120 B4 runs and 120 control-plane jobs finished; no cap was reached, no claim was dropped.
`bench/results/confirm/` (`trust_test.md`, per-dataset `results.md`, `control_runs.jsonl`, `runs.jsonl`).

| Dataset | Claims | Auto-accepted | Rumor Mill right when accepted | Rumor Mill right when escalated | Rumor Mill right overall |
|---|---|---|---|---|---|
| FEVER | 90 | 76 (84%) | 50 / 76 (66%) | 11 / 14 (79%) | 61 / 90 (68%) |
| AVeriTeC | 30 | 12 (40%) | 6 / 12 (50%) | 11 / 18 (61%) | 17 / 30 (57%) |
| Both | 120 | 88 (73%) | 56 / 88 (64%) | 22 / 32 (69%) | 78 / 120 (65%) |

**Primary test: p = 0.91. H-T is not supported.** On fresh claims, accepted verdicts were *not* more
often right than escalated ones; the point estimate goes the other way on both datasets. The
exploratory gap on the test split (70% vs 42%) did not replicate.

Descriptive (not tested, read after the result):
- The auto-accept is still wrong on shared blind spots: 14 of FEVER's 26 wrong accepts are gold
  *NOT ENOUGH INFO* claims both workers called *refuted* (failure mode 1 in RESULTS_AND_LIMITS); on
  AVeriTeC 4 of 6 are *Conflicting* claims accepted as *refuted*.
- Escalations here were driven by the SDK worker's errors: on FEVER it was right on only 2 of the
  14 disagreements (Rumor Mill 11), and alone it scored 52 / 90 (58%), against 36 / 50 (72%) on the
  test split. When the second worker is the weaker one, disagreement flags *its* mistakes, not
  Rumor Mill's, so "escalated" no longer means "Rumor Mill is likely wrong".
- Rumor Mill alone: FEVER 68% (test split 70%), AVeriTeC 57% (52%): stable. SDK alone: FEVER 58%,
  AVeriTeC 43% (test split 72%, 48%).

What we conclude: the control plane's agreement rule is **not** a reliable confidence signal for
Rumor Mill's verdicts. Its value is the verification gate (fabricated or altered quotes never pass)
and a human path for disagreements, not better accuracy on what it accepts alone.

### Deviation, recorded after the results (Dec 3, evening)

The `git pull --rebase` that published this registration (13:33) also brought in a teammate's commit
(`94f99d8`, key redaction and an app cost meter), so the batch ran on that code, not on the exact
plan/5 code the "System (frozen)" section promises. What it changed for these runs:
- **Workers and gate:** only error text is redacted (search / open failures, worker errors, review
  reasons). No B4 or SDK tool result in the batch contained a key, so what the models saw and what the
  gate checked are unchanged.
- **Event log only:** the first redaction pattern had no word boundary and mangled 28 URL / note
  strings in the AVeriTeC runs' *stored events* (e.g. `face-mask-…` → `face-ma[redacted key]`). The
  orchestrator reads sources and evidence from their own tables (clean), and the committed
  `runs.jsonl` records contain no mangled ID, so verdicts, citations and gate checks are unaffected;
  the 4 failed verifications are the SDK worker's own quote mismatches. Fixed the same evening
  (`redact.py` now anchors keys at a token start; regression test with these URLs).

No result above changes.
