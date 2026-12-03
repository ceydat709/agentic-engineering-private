# Reflection: Ceyda Topcu

> DRAFT written with the coding agent from our session notes. Ceyda: rewrite this in your own words before
> submitting; keep only what you agree with.

**Question:** which human correction most changed the system, and how did the harness preserve it?

## The correction

Midway through the improvement round I kept asking the agent "is it improving?", and the answers were built
on dev-claim numbers and partial runs. I told it I wanted true results, not encouraging ones. That changed
how we worked more than any code change: from then on, every experiment had its rules written and committed
before it ran (which claims, which configs, what counts as a win), and every number in our tables had to be
regenerated from recorded runs.

It also changed what we found. Under those rules, our B4 round did not beat B3 on the test split (1 claim
gained, 2 lost), and majority voting over three single-agent runs (B0x3) was no better than one. We report
both. The same discipline told us where the real problem was: our agents agree with each other most of the
time, and on AVeriTeC they are wrong together about half of the times they agree. That finding is why the
control plane sends disagreements, failed checks and adjudicator overrides to a person instead of trusting
agreement blindly, and why the boundary-of-trust card names correlated errors as our highest risk.

## How the harness preserves it

- **Pre-registration in the repo:** experiment rules are committed before results (`plan/4`, `plan/5`
  "Evaluation"), so the git history shows the order.
- **Regenerate, don't edit:** `bench/analyze.py`, `bench.scorer --check` and `control_eval --check` rebuild
  every table from `runs.jsonl` and fail if a committed table doesn't match.
- **Frozen splits:** dev, dev2 and test claims are separate files; tuning only ever touched dev and dev2.
- **Spend caps in code:** real-model runs refuse to start without `--budget-usd`, so "one more run to see if
  it improves" has a visible price.
- **Reviews become cases:** `export-reviews` turns a person's decision on an escalated claim into a labelled
  dev case, so a human correction in the product feeds the next prompt round instead of being forgotten.

## The second one

When I shared the final-project brief, it showed we had been optimizing the wrong target: the spec we wrote
from the blank templates put concurrency and resume out of scope, but the brief's minimum bar is a control
plane. That is why the control plane exists. It's preserved as a scope-change section in the spec, plan/5 and
`docs/RUBRIC.md`, which map every requirement to code and a test.
