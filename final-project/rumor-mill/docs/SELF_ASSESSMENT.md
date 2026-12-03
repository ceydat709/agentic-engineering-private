# Honest self-assessment

What works, what doesn't, what we measured and what we only believe. Numbers come from committed tables
(`bench/results/…/analysis.md`, regenerated from run records); n is small everywhere, so we report counts
and exact paired tests and claim no significance we don't have.

## What the results say

| Result | Evidence | Verdict |
|---|---|---|
| Multi-agent Rumor Mill beats one agent | Held-out: B0 → B3 FEVER 13 → 17 / 20, AVeriTeC 8 → 12 / 20; test (AVeriTeC): B0 22 / 50 → B3 27 / 50 (7 gained, 2 lost, p = 0.18) | **Consistent direction, not significant.** About 2.3× the cost per run. |
| Our improvement round (B4: v3.1 prompts + consensus guard) helps | Test (AVeriTeC): B3 27 / 50 → B4 26 / 50 (1 gained, 2 lost) | **No.** It removed adjudicator overrides (4 → 0) and harmful revisions (3 → 0), but accuracy did not move. |
| The gain is just "more samples" | B0x3 (majority of 3 single-agent runs) 23 / 50 vs B3 27 / 50 | **Not only that.** Structure did better than voting at similar cost; still p = 0.29. |
| H1: source evaluation reduces duplicated sources | Cited items sharing a source rose (B3 68, B4 92 on AVeriTeC test) | **Not supported** as measured. |
| H2: debate amplifies correlated errors | Investigators agree on 80–95% of claims; when they agree and are wrong, debate almost never fixes it (2 of 19, 1 of 22) | **Supported**: the main failure is shared blind spots, not debate spreading them. |
| Control plane: does a second, different worker plus a code gate beat one agent? | Pre-registered in plan/5; results in `bench/results/control/` | **Pending at the time of writing** (AVeriTeC run ~$3, FEVER needs the index machine). Whatever it shows is reported as is. |

## Where it fails (failure analysis)

1. **"Not enough evidence" read as "refuted."** On AVeriTeC test claims whose gold is *Not Enough Evidence*,
   B4 answered *Refuted* 6 of 13 times. The agents treat "I found no support" as "it's false."
2. **Conflicting / cherry-picking claims.** Gold *Conflicting* claims were called *Refuted* 5 of 13 times.
   Detecting a technically-true-but-misleading claim needs judgment our prompts don't give.
3. **Shared blind spots.** Same model, same search engine: when both investigators miss, nothing downstream
   recovers. This is also the control plane's biggest risk (below).
4. **Adjudicator overrides (fixed).** Before the guard, the adjudicator overrode both debaters 7 times on
   held-out claims (B2 and B3) and was right once; on test claims B3 did it 4 times (2 right). With B4's
   guard it happened 0 times, and in the control plane a remaining override is a review flag.
5. **Hedging (fixed, partly).** v3 prompts moved decisive answers to hedges; v3.1 requires a reason.
6. **Quote ≠ support.** Every citation is verified to exist in retrieved text, but nothing checks that the
   passage actually supports the label. A real quote can back a wrong verdict.

## Is agreement a confidence signal? (calibration)

The control plane auto-accepts when both workers agree, so this is the question that matters.

| Data | Agree after first pass | Wrong together | Disagree | Final right when they disagreed |
|---|---|---|---|---|
| AVeriTeC test, B4 | 41 / 50 | 22 | 9 | 6 / 9 |
| AVeriTeC test, B3 | 40 / 50 | 19 | 10 | 5 / 10 |
| FEVER held-out, B3 | 18 / 20 | 3 | 2 | 2 / 2 |
| FEVER held-out, B2 | 19 / 20 | 4 | 1 | 1 / 1 |

On clean, encyclopedic claims (FEVER) agreement is a good signal. On real-world claims (AVeriTeC) it is
barely better than a coin: same-model agents agree confidently and are wrong together about half the time.
We expect the cross-harness gate to escalate more usefully than within-harness agreement because the SDK
worker searches on its own, but it shares the model, so we do not claim that until the control eval runs.

## Production gap analysis

| Production needs | We have | Gap |
|---|---|---|
| Many concurrent jobs across machines | One SQLite file (WAL), asyncio workers, one process dispatching | A real queue (e.g. Postgres / SQS) and leases instead of a single dispatcher |
| Multi-user access | Localhost only, no auth | Auth, per-user budgets, an audit log of reviewer actions |
| Independent second opinion | Two harnesses, **one model** (course rule) | A worker on a different model family |
| Evidence that supports the verdict | Quotes verified to exist | An entailment check per quote, or human sampling of accepted verdicts |
| Calibrated auto-accept | Accept on agreement | Measured accept precision per claim type; route low-precision types to review always |
| Cost control | Per-run ledger, budget stop before dispatch | Mid-run cancellation by spend, per-tenant caps, provider-side usage reconciliation |
| Live web retrieval at scale | Tavily free tier, private-address guard | Rate limits, caching, robots / terms handling |
| Learning from reviews | `export-reviews` → labelled dev cases | Scheduled re-evaluation on those cases before any prompt change ships |

## What we'd grade ourselves down on

- The FEVER half of the final test benchmark was not run on time (it needs the machine with the FEVER index).
- Our improvement round didn't improve accuracy; we kept it because it removed two failure modes, not
  because it scored better.
- The control-plane evaluation is pre-registered but, at the time of writing, not yet run.
- The original spec put concurrency and resume out of scope because it was written before we had the
  brief; the control plane was added late (Dec 2). It is fully tested on fakes but has less real-model
  mileage than the Rumor Mill core.
