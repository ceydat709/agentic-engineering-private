# Evaluation summary

Every number here comes from recorded runs in [bench/results/](../bench/results/). The full analysis is in
[RESULTS_AND_LIMITS.md](RESULTS_AND_LIMITS.md).

## How we evaluate

Each claim runs through the same code the app uses, against fixed offline sources (Wikipedia pages for FEVER,
a saved document store per claim for AVeriTeC). The scorer then compares the verdict with the benchmark's label.
A run that gives no verdict counts as wrong.

| ID | Setup | What changes |
|---|---|---|
| B0 | One agent | Baseline, with the same total search limits |
| B1 | Research + Skeptic + Adjudicator | Adds separate roles |
| B2 | B1 + debate | Adds communication |
| B3 | B2 + Source Evaluator | Adds source ratings |
| B4 | B3 + revised prompts and a guard on adjudicator overrides | The final Rumor Mill |

A single agent built on the OpenAI Agents SDK is a second baseline.

## pass@1 and pass@5 on two models

Five runs of the same 20 FEVER test claims per system and model, 400 runs in all.

| Model | System | pass@1 | pass@5 | pass^5 | No verdict | Cost per run |
|---|---|---|---|---|---|---|
| gpt-5.6-luna | Rumor Mill (B4) | 75% | 85% | 65% | 0 | $0.023 |
| gpt-5.6-luna | One agent (B0) | 68% | 75% | 60% | 0 | $0.007 |
| gpt-5.4-nano | Rumor Mill (B4) | 68% | 90% | 40% | 0 | $0.014 |
| gpt-5.4-nano | One agent (B0) | 76% | 95% | 60% | 7 | $0.003 |

**pass@1** is the share of single runs that were right. **pass@5** is the share of claims right in at least one of five
runs. **pass^5** is the share right in all five, which is the stricter measure of reliability.

- **Rumor Mill's lead did not carry over to nano.** It was ahead of one agent on luna and behind it on nano. Our prompts were
  tuned only on luna. With 20 claims, neither gap is strong evidence.
- **Rumor Mill always reached a verdict.** On nano, the single agent failed to cite valid evidence in 7 of 100 runs.
- On luna, runs 1 to 3 are from Dec 3, and runs 4 and 5 are from Dec 10. The prompts are the same.

Table and records: [pass5/](../bench/results/pass5/). Each model's `runs.jsonl` holds the results and `events.jsonl.gz` holds the logs.

## Multi-agent vs. one agent

The rules were committed before this test ran on 350 claims nobody had used, all on `gpt-5.6-luna`. Each system ran
once per claim, so the score is its pass@1.

| System | pass@1 |
|---|---|
| Rumor Mill (B4) | 268/350 (77%) |
| One agent, same model (B0) | 255/350 (73%) |
| One agent, OpenAI Agents SDK | 243/350 (69%) |

Both gaps are significant (p = 0.043 and p = 0.0008, one-sided exact McNemar with Holm correction). The gap with B0 is
narrow: leaving out B0's four runs with no verdict gives p = 0.092. Rumor Mill costs about 3.5 times as much as B0.
Details: [plan/7](../plan/7-power-test.md).

## Ablations, and how the eval changed the project

First held-out round, 20 claims per dataset (too few for significance):

| | B0 | B1 | B2 | B3 |
|---|---|---|---|---|
| FEVER | 13/20 | 16/20 | 18/20 | 17/20 |
| AVeriTeC | 8/20 | 11/20 | 11/20 | 12/20 |

Final test round, 50 claims per dataset:

| | B0 | B3 | B4 | Best of 3 single-agent votes |
|---|---|---|---|---|
| FEVER | 34/50 | 34/50 | 35/50 | 33/50 |
| AVeriTeC | 22/50 | 27/50 | 26/50 | 23/50 |

What we changed because of these results:

1. **Prompts v2.** Development runs showed agents searching over 20 times but opening 1 to 3 documents. We rewrote the prompts.
2. **B4.** The Adjudicator overruled two agents who agreed 7 times, and was right once. B4's guard took overrides
   from 8 to 0 on the test claims. Accuracy did not change.
3. **A code check instead of a model judge** decides between Rumor Mill and the SDK agent, for the same reason.

## Test and eval sets

- **Splits.** Development claims were used for tuning. Held-out, test, confirmation and 350-claim sets were frozen and
  committed before their runs, with a fixed seed. Development and held-out claims never overlap.
- **Labels.** Claims and answers are in separate files in [bench/samples/](../bench/samples/). Only the scorer opens the answers.

## Preventing cheating

| Risk | Control | Test in `test_bench.py` |
|---|---|---|
| An agent sees the answer | The harness refuses a claims file that contains labels, and a marker test scans every model input | `test_claims_file_with_gold_fields_is_refused`, `test_gold_never_reaches_a_model` |
| An agent finds the published fact-check | Live web search is refused; AVeriTeC runs exclude the claim's own fact-check article | `test_live_retrieval_is_refused` |
| We pick results we like | Rules are committed before the large tests; failed runs are never dropped | `test_failed_runs_rerun_and_their_cost_still_counts` |
| Someone edits a results table | Tables regenerate from recorded runs | `test_scorer_and_regeneration`, `test_committed_analysis_regenerates_from_recorded_runs` |

## Is the eval itself accurate?

- The FEVER score was matched against the official scorer on 20,006 records. The AVeriTeC score follows the official 2024 method.
- The eval can tell systems apart: 350 claims separated B4 from both baselines, while 50 claims could not.
- It can also prove us wrong. An early result suggested that agreement between two agents signals a correct answer. It failed
  on 120 new claims (p = 0.91), and we report the failure.

**Limits**

- The models may remember FEVER's Wikipedia facts from training. Every verdict must quote a retrieved passage, but that does not
  rule memory out. It affects all systems alike.
- FEVER counts a claim as "not enough info" unless a passage clearly contradicts it. Some answers scored wrong are arguable.
- We check that a quote exists, not that it truly supports the verdict.
- The pass@5 test has only 20 claims, and the 350-claim test covers only one model and one dataset.

## Rerun it

From `final-project/rumor-mill/`. The first two need no key:

```bash
backend/.venv/bin/python -m bench.pass_at_k --dir bench/results/pass5 --check
DRY=1 bash bench/run_pass5.sh
bash bench/run_pass5.sh
```

The last one makes paid calls and needs an OpenAI key and the FEVER index (see the [README](../README.md)).
