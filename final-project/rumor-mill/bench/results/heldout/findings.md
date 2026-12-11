# Held-out benchmark: findings for the demo

Ceyda, Dec 1. Numbers come from `analysis.md` (regenerate with `bench/analyze.py`) and the scorer's
`results.md`. Debate examples come from the raw AVeriTeC event log (`bench/runs/raw/`, gitignored;
print any run with `bench/show_run.py`). 20 held-out claims per dataset, the same claims in every config,
`gpt-5.6-luna` for every role, prompts v2.

**Caveat on every slide:** at n = 20, no difference between configs is statistically significant
(exact paired McNemar; B0 -> B3 gains 5 claims and loses 1 on each dataset, p = 0.22). Directions are
consistent across both datasets, but they are directions, not proof.

## Headline

| | B0 single agent | B1 + specialists | B2 + debate | B3 + source evaluator |
|---|---|---|---|---|
| FEVER accuracy | 13/20 | 16/20 | **18/20** | 17/20 |
| AVeriTeC accuracy | 8/20 | 11/20 | 11/20 | **12/20** |
| FEVER $ / run | 0.006 | 0.010 | 0.016 | 0.021 |
| AVeriTeC $ / run | 0.014 | 0.023 | 0.029 | 0.034 |

## 1. Where the gains come from: knowing when not to answer

The whole FEVER gain is on claims whose gold label is NOT ENOUGH INFO. B0 answered 6 of the 7
such claims with a confident SUPPORTS or REFUTES; B3 got 6 of 7 right. On SUPPORTS and REFUTES
claims, B0 and B3 are level (12 vs 11 right; B3 hedged on 2 REFUTES claims, B0 on 1).

AVeriTeC tells the same story. B0 got 0 of 5 "Conflicting Evidence" claims and 0 of 5 "Not Enough
Evidence" claims right; B3 got 3 and 2. On Supported/Refuted, B0 is slightly ahead (8 vs 7 of 10).

Debate pushes in this direction too: on FEVER, 13 of 17 debate revisions moved an agent from a
decisive label to a hedge. So the multi-agent setup mostly buys **calibration**: a Skeptic and a
debate make the system say "not enough evidence" when that's the truth, at a small cost of
sometimes hedging when the answer was decisive.

## 2. Debate (H2): helps when agents disagree, can't fix errors they share

- **The agents usually agree before debate starts:** after the independent first pass they agree on
  17/20 AVeriTeC claims and 18-19/20 FEVER claims, so debate rarely has a disagreement to work on.
- **When they disagree, debate works:** the final verdict was right in 8 of the 9 disagreements
  (both datasets, B2 and B3).
- **When they agree and are both wrong, debate almost never helps:** on AVeriTeC both agents were
  wrong together on 7 claims (in both B2 and B3) and debate fixed none of them; on FEVER it fixed 3
  of 7. Both agents run on the same model and see similar search results, so their errors are
  correlated. This supports the "correlated errors" half of H2: independence between agents is
  weaker than it looks.
- **Harmful revisions are rare:** 3 of 160 agent positions in the debate configs moved from right to
  wrong; 11 moved from wrong to right.

### Example: debate helps (AVeriTeC claim 472, B3, `bench_averitec_472_B3_1_a1`)
Claim: Trump said "We have already built 300 miles of border wall." The Skeptic pointed to the
official transcript, where Trump says 300 miles would be reached in two weeks. Research had called it
"conflicting" because an official at the same event said 300 miles were already in place; it conceded
in round 1. Verdict: Refuted (correct). **Debate works when one side can point to a specific,
checkable source.**

### Example: debate helps (AVeriTeC claim 82, B2, `bench_averitec_82_B2_1_a1`)
Claim: US lockdowns were partly responsible for non-COVID excess deaths in 2020. Research said
Supported; the Skeptic argued that the sources show a plausible mechanism, not a measured causal share.
Research revised to Not Enough Evidence; the gold label is Not Enough Evidence.

### Example: debate hurts (AVeriTeC claim 59, B2, `bench_averitec_59_B2_1_a1`)
Claim: a scam sends Santander customers fake bank cards. Research started at "insufficient evidence"
(the gold label). The Skeptic argued that a different, real Santander scam (fake cards used at ATMs)
made the evidence "conflicting", and Research switched. The Adjudicator then rechecked, found nothing
about mailed cards, and ruled **Refuted**: it turned "no evidence found" into "false". The same claim
in B3 ended correctly at Not Enough Evidence, so this is also a run-to-run variability story.

### Example: FEVER claim 138884 (B3), still to read
"Yale University's alumni includes five billionaires" (gold SUPPORTS). Both agents moved from
supported to conflicting during debate (the 2 FEVER harmful revisions), and the Adjudicator still
ruled Supported. Needs the FEVER event log from Nicole to explain why the agents switched.

## 3. The Adjudicator overruling a unanimous debate is the main failure point

In 7 runs both debaters ended on the same label and the Adjudicator ruled something else. It was
right once (Yale, above) and wrong 6 times. On AVeriTeC it was wrong all 5 times, each time replacing
the debaters' "conflicting evidence" with Supported or Refuted; in 2 of those (claims 58 and 269) the
debaters were right. **Design lesson:** when the Adjudicator goes against both debaters, flag the verdict
as low confidence or require an explicit justification. (Not changed before the demo; this is a finding,
not a fix.)

## 4. Source Evaluator (H1): no measurable benefit at this size

B2 -> B3: FEVER 0 claims gained, 1 lost; AVeriTeC 2 gained, 1 lost (p = 1.0 for both). Citations from
an already-cited source went down on AVeriTeC (45 of 94 citations in B2, 34 of 82 in B3) and up on
FEVER (6 of 36 to 10 of 42), so there's no consistent effect on duplicated sources either. H1 is not
supported by this benchmark. It costs about 15-30% more per run and 45% more time.

## 5. Evidence quality: the verdicts are better than the evidence behind them

- **FEVER score** (right label + a complete gold evidence set among the first 5 cited sentences):
  B3 0.70 vs accuracy 0.85, B2 0.85 vs 0.90. Most right verdicts cite the right Wikipedia sentences.
- **AVeriTeC score** (right label + evidence matching the gold question-answer pairs above the
  official 0.25 METEOR cutoff): 0.10 (B0) and 0.20 (B1-B3). In B3, only 4 of the 12 right verdicts
  also clear the evidence bar.
- **Why it's low:** not the question format (with perfect answers, our query-as-question format scores
  0.846 and clears the cutoff on 100% of claims; `bench.check_averitec_formats`), and not too few
  citations (B1-B3 always cite enough items to clear the cutoff in principle). It's that the passages we
  quote don't overlap much with the gold answers, which the annotators wrote themselves. Our quotes are
  verbatim web text by design, so some of this gap is built into the metric.

## 6. Cost and time (H3)

B3 vs B0: FEVER 3.5x the cost ($0.021 vs $0.006 per claim) and 2.1x the time (64 s vs 31 s);
AVeriTeC 2.4x the cost ($0.034 vs $0.014) and 1.9x the time (80 s vs 42 s). B2 gets FEVER's best
accuracy at about 78% of B3's cost.

## 7. Reliability

5 held-out claims repeated 3 times in B0 and in B3: all three runs agreed on 3 of 5 claims in each
config. Too few to compare, but enough to say single-run results on individual claims vary (see claim 59).

## Suggested slides

1. The question: does communication between specialized agents improve fact-checking, or amplify errors?
2. Architecture: Research + Skeptic -> Source Evaluator -> debate -> Adjudicator, with the live graph.
3. Results table (above) with the n = 20 caveat on the slide itself.
4. Where the gains come from: calibration on "not enough evidence" (finding 1).
5. Debate: helps on disagreements, blind to shared errors (finding 2), with the Trump example.
6. When it fails: the Santander example and the Adjudicator override pattern (findings 2-3).
7. Evidence quality vs verdict accuracy (finding 5), and cost (finding 6).
8. What we'd change: diversify the agents (different models or retrieval) to break correlated
   errors; guard Adjudicator overrides; a larger benchmark to test significance.

## Notes for the results slide

- AVeriTeC evidence is limited to the organisers' pre-claim-date knowledge store; we don't re-check dates.
- AVeriTeC score questions are our search queries, not generated questions.
- FEVER search tuning was checked on dev *and* held-out claims (see `retrieval/fever.py`).
- Prompts v2 were tuned on dev claims only.
