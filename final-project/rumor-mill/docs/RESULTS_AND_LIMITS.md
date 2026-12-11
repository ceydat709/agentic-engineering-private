# Results, failures and limits

*Detailed results analysis, written with a coding agent. The team's hand-written self-assessment is
[SELF_ASSESSMENT.md](SELF_ASSESSMENT.md); the short version of the evaluation is [EVAL_SUMMARY.md](EVAL_SUMMARY.md).*

What works, what doesn't, what we measured and what we only believe. Numbers come from committed tables
(`bench/results/…/analysis.md`, regenerated from run records); n is small everywhere, so we report counts
and exact paired tests and claim no significance we don't have.

## What the results say

| Result | Evidence | Verdict |
|---|---|---|
| **Multi-agent Rumor Mill beats one agent (pre-registered, powered; plan/7)** | 350 fresh FEVER claims (`bench/results/power/fever/`): B4 268 (77%), B0 255 (73%), Agents SDK agent 243 (69%). B4 vs SDK 42 won / 17 lost, **p = 0.0008**; B4 vs B0 31 / 18, **p = 0.043** (one-sided exact McNemar, Holm 0.05) | **Yes, both significant.** H1 is robust; H2 is marginal and rests on the registered rule that no verdict counts as wrong (excluding B0's 4 no-verdict claims gives p = 0.092). The gain is modest (+4 to +7 points) for 3.5x–14x the cost. Earlier small-sample comparisons below pointed the same way but could not show it. |
| Multi-agent Rumor Mill beats one agent (earlier, small samples) | Held-out: B0 → B3 FEVER 13 → 17 / 20, AVeriTeC 8 → 12 / 20; test: AVeriTeC B0 22 / 50 → B3 27 / 50 (7 gained, 2 lost, p = 0.18), FEVER 34 / 50 → 34 / 50 (6 gained, 6 lost); pooled 13 gained, 8 lost (p = 0.38) | **Helps on AVeriTeC, not on FEVER test claims; not significant.** About 2.3–3.3× the cost per run. |
| Our improvement round (B4: v3.1 prompts + consensus guard) helps | Test: AVeriTeC B3 27 / 50 → B4 26 / 50 (1 gained, 2 lost); FEVER 34 → 35 / 50 (2 gained, 1 lost); pooled 3 / 3 | **No.** It removed adjudicator overrides (AVeriTeC 4 → 0, FEVER 4 → 0) and cut harmful revisions (3 → 0, 7 → 4), but accuracy did not move. |
| The gain is just "more samples" | B0x3 (majority of 3 single-agent runs) vs B3: AVeriTeC 23 vs 27 / 50, FEVER 33 vs 34 / 50; pooled 13 gained, 8 lost (p = 0.38) | **Not only that, but close.** Structure did a little better than voting at similar cost; not significant. |
| H1: source evaluation reduces duplicated sources | Cited items sharing a source rose (B3 68, B4 92 on AVeriTeC test) | **Not supported** as measured. |
| H2: debate amplifies correlated errors | Investigators agree on 80–95% of claims; when they agree and are wrong, debate almost never fixes it (2 of 19, 1 of 22) | **Supported**: the main failure is shared blind spots, not debate spreading them. |
| Control plane: does a second, different worker plus a code gate beat one agent? | AVeriTeC test, 50 claims: auto-accepted right 17 / 30 (57%) vs Rumor Mill alone 26 / 50 (52%); escalated claims are harder (Rumor Mill right on 9 / 20). FEVER test, 50 claims: auto-accepted right 30 / 37 (81%) vs Rumor Mill alone 35 / 50 (70%); Rumor Mill right on 5 / 13 escalated (`bench/results/control/<dataset>/`) | **In the expected direction on both datasets, larger on FEVER; not tested for significance.** The gate accepts 13 (AVeriTeC) and 7 (FEVER) wrong verdicts that both workers shared. |
| A single SDK agent is a much cheaper worker | AVeriTeC: Agents SDK alone 24 / 50 (48%) at $0.008 per claim vs Rumor Mill 26 / 50 at $0.035. FEVER: SDK 36 / 50 (72%) at $0.0014 vs Rumor Mill 35 / 50 at $0.022 | **Close accuracy at a quarter (AVeriTeC) to a fifteenth (FEVER) of the cost**: the multi-agent harness buys little on these splits. |
| Is the control plane's auto-accept a confidence signal? (pre-registered, plan/6) | Exploratory on the 100 test claims: Rumor Mill right on 47 / 67 accepted vs 14 / 33 escalated (p = 0.014, stratified). **Confirmation on 120 fresh claims** (90 FEVER + 30 AVeriTeC, `bench/results/confirm/`): 56 / 88 accepted (64%) vs 22 / 32 escalated (69%), **p = 0.91** | **No: did not replicate.** On fresh claims the SDK worker was weaker (FEVER 58% vs 72% before), so disagreements flagged its errors rather than Rumor Mill's. We also searched six rules (voting, a refutation audit) for one that beats Rumor Mill alone without a person; none did (plan/6). |
| Reliability (pass^k), 20 claims × 3 runs | AVeriTeC: Rumor Mill pass^1 0.60, pass^3 0.55, same answer 0.90; SDK 0.55 / 0.45 / 0.75; control plane right-and-auto-accepted 0.38 / 0.25; never wrong on its own 0.87 / 0.75. FEVER: Rumor Mill 0.75 / 0.70 / 0.90; SDK 0.67 / 0.60 / 0.85; right-and-auto-accepted 0.55 / 0.45; never wrong on its own 0.87 / 0.85 | **Rumor Mill is the more consistent worker; the control plane trades answers for safety**: it answers alone less often, and it never put out a wrong label in 3 runs on 15 of 20 AVeriTeC and 17 of 20 FEVER claims. |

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

## What the gate caught and what it let through

- **Let through (13 wrong auto-accepts of 30):** gold *Not Enough Evidence* accepted as refuted (4) or
  conflicting (3); gold *Conflicting* accepted as refuted (4); one supported → conflicting, one refuted →
  insufficient. These are the same confusions as failure modes 1 and 2 above: both workers make them together.
- **Caught (7 quote failures, all from the SDK worker):** one real misattribution (claim 73: the worker
  wrote "Police say there is no report…", but the source attributes it to someone else); one added word
  ("Donald" before "Trump Jr."); five formatting near-misses: an en dash returned as a control character,
  an "ff" ligature from a PDF, and a missing or extra quotation mark or full stop. The gate is
  strict by design; normalizing ligatures and edge punctuation would cut false escalations, but we did not
  change it after seeing results.
- **Disagreements (13):** sent to a person; Rumor Mill was right on 9 of all 20 escalated claims, the SDK
  worker on 7.

## Is agreement a confidence signal? (calibration)

The control plane auto-accepts when both workers agree, so this is the question that matters.

| Data | Agree after first pass | Wrong together | Disagree | Final right when they disagreed |
|---|---|---|---|---|
| AVeriTeC test, B4 | 41 / 50 | 22 | 9 | 6 / 9 |
| AVeriTeC test, B3 | 40 / 50 | 19 | 10 | 5 / 10 |
| FEVER held-out, B3 | 18 / 20 | 3 | 2 | 2 / 2 |
| FEVER held-out, B2 | 19 / 20 | 4 | 1 | 1 / 1 |
| FEVER test, B4 | 42 / 50 | 10 | 8 | 2 / 8 |
| FEVER test, B3 | 43 / 50 | 12 | 7 | 5 / 7 |

On clean, encyclopedic claims (FEVER) agreement is a better signal (right on about 75% of agreed test claims, about 80% on held-out). On real-world claims (AVeriTeC) it is
barely better than a coin: same-model agents agree confidently and are wrong together about half the time.
Across harnesses it is a little better: when Rumor Mill and the SDK worker agreed with verified quotes, they
were right 17 of 30 times (57%), against 52% for Rumor Mill overall; on FEVER, 30 of 37 (81%) against 70%. Searching independently helps a little;
sharing a model limits it.

## Production gap analysis

| Production needs | We have | Gap |
|---|---|---|
| Many concurrent jobs across machines | One SQLite file (WAL), asyncio workers, one process dispatching | A real queue (e.g. Postgres / SQS) and leases instead of a single dispatcher |
| Multi-user access | Localhost only, no auth | Auth, per-user budgets, an audit log of reviewer actions |
| Independent second opinion | Two harnesses, **one model** | A worker on a different model family |
| Evidence that supports the verdict | Quotes verified to exist | An entailment check per quote, or human sampling of accepted verdicts |
| Calibrated auto-accept | Accept on agreement | Measured accept precision per claim type; route low-precision types to review always |
| Cost control | Per-run ledger, budget stop before dispatch | Mid-run cancellation by spend, per-tenant caps, provider-side usage reconciliation |
| Live web retrieval at scale | Tavily free tier, private-address guard | Rate limits, caching, robots / terms handling |
| Learning from reviews | `export-reviews` → labelled dev cases | Scheduled re-evaluation on those cases before any prompt change ships |

## What we'd grade ourselves down on

- Our one significant accuracy result (plan/7) needed 350 claims and a team member's own key after the course
  allocation ran out; H2 (vs B0) passes only narrowly. FEVER only: AVeriTeC was too costly to power.

- Our best-looking control-plane result (accepted verdicts right far more often than escalated ones) was
  found after the fact and **failed its pre-registered confirmation** (p = 0.91 on 120 fresh claims). We
  report the confirmation, not the exploratory number.

- The FEVER half of the final test benchmark and its control eval ran a day after AVeriTeC (Dec 3), because
  they need the machine with the FEVER index. On FEVER test claims, B3 did no better than B0 (34 / 50 each).
- Our improvement round didn't improve accuracy; we kept it because it removed two failure modes, not
  because it scored better.
- The control-plane evaluation's first AVeriTeC run was broken (a missing package; all 50 SDK
  jobs failed and the broken table was pushed before we read it; episode E8). One reliability row was added
  after the results because the pre-registered "decision" row could never differ from the row above it
  (plan/5 says so).
- The original spec put concurrency and resume out of scope because it was written before we had the
  brief; the control plane was added late (Dec 2). It is fully tested on fakes but has less real-model
  mileage than the Rumor Mill core.
