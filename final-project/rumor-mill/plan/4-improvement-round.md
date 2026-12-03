# Improvement round (Ceyda, Dec 1-3)

Goal: make Rumor Mill measurably better for the Google presentation, and show it on claims nobody
tuned on. Model and money stay within the course rules: `gpt-5.6-luna` for every role, about $19 left
of $25 (keep ~$3 for the demo).

## The rule

The **test split is frozen before any change**: 50 FEVER + 50 AVeriTeC claims
(`bench/samples/*_test_*.jsonl`, `make_samples --test 50`, disjoint from dev and held-out; the
script refuses to run if dev or held-out would change). All tuning uses **dev claims only**. The
test split is run **once**, at the end, by `bench/run_final.sh`. The held-out results stay as they are.

## What changes: config B4 (B3 + fixes); B0-B3 untouched

| Held-out finding (`bench/results/heldout/findings.md`) | B4 change | Where |
|---|---|---|
| Adjudicator overruled a unanimous debate 7 times, wrong 6 (v2 told it investigators are over-cautious) | v3 Adjudicator prompt: a unanimous debate is the default. **Consensus guard** in code: an override is sent back once to be justified; if kept, the verdict says so in its qualifications | `agents/prompts.py`, `orchestrator/stages.py::adjudicate` |
| Research and Skeptic agree before debate on 85-95% of claims and share mistakes | v3 Skeptic searches differently on purpose: the claim's origin, what would be true if it were false, corrections and official statements | `agents/prompts.py` |
| Evidence rarely matches gold; reports list quotes, not reasoning | v3 Research and Skeptic work from 2-4 verification questions and record the question each quote answers (`note`). The AVeriTeC score uses that question when present (same rule for every config) | `agents/prompts.py`, `bench/scorer.py` |

Tests: `backend/tests/test_b4_improvements.py` (B4 gets v3 prompts and B0-B3 don't; the guard sends
an override back once, keeps an insisted override with a visible note, and stays out of the way when
investigators disagree or in B3).

## Steps

- [x] Freeze the AVeriTeC test split (Dec 1).
- [x] Freeze the FEVER test split; both splits committed before any B4 code (`bd2b91f`, Dec 1 20:32).
- [x] All 50 AVeriTeC test claims are in the knowledge store (1.35 GB to download on the machine that runs them).
- [x] B4 code + tests on fakes (Dec 1).
- [x] `DRY_RUN=1 bash bench/run_final.sh` passes on a Mac (free rehearsal).
- [x] Tune on **dev** only (AVeriTeC; $2.13; runs in gitignored `bench/runs/raw/tune-v3*/`):
  - v3 on the 10 dev claims: 4/10 (B3: 4/10), but hedged on 9 of 10 and never said supported: agents that started right
    talked each other into insufficient/conflicting because no source repeated an approximate figure exactly (claims 221, 104).
  - v3.1 adds "hedging needs a reason" (prompts and debate). Checked on 20 extra dev claims (`averitec_dev2_*`, drawn after
    the test split): **B3 10/20, B4 12/20, 2 gained, 0 lost**. Both gains are the intended mechanisms: the guard stopped an
    Adjudicator override of a correct unanimous debate (105), and the Skeptic caught a cherry-picked claim (101).
    On the original 10, v3.1 scored 2/10; v3 vs v3.1 differ on claims the change doesn't touch, i.e. run-to-run noise.
    All 30 dev claims: B3 14, B4 14.
  - **Decision (Dec 1): freeze B4 at v3.1.** 30 claims can't separate the configs; more tuning would chase noise. No
    prompt or code change to B0-B4 after this line until the test split has run.
- [x] Final run on the test split (AVeriTeC Dec 2, FEVER Dec 3), one dataset per machine if needed: `DATASETS=averitec bash bench/run_final.sh` (Ceyda's Mac, ~$4.50, cap $7) and `DATASETS=fever bash bench/run_final.sh` (machine with the FEVER index, ~$2.50, cap $4). Each pushes `bench/results/test/<dataset>/` and leaves `test_runs_<dataset>.zip` on the Desktop.
- [ ] Analysis of B0 vs B3 vs B4 on the test split; update findings and slides. Tables are generated (`bench/results/test/*/analysis.md`, `analysis_pooled.md`); slides still need them.
- [ ] If B4 wins, decide whether the live demo uses B4 (the API defaults to B3). B4 did not win: AVeriTeC B3 27 / B4 26, FEVER B3 34 / B4 35, pooled 3 gained / 3 lost.

## Experiment 2: is it the agents, or just more compute? (rules fixed Dec 1, ~22:00, before results)

Why: published work finds that most gains credited to multi-agent debate come from majority
voting, and that debate rarely beats self-consistency at equal compute (Choi et al., NeurIPS 2025,
"Debate or Vote"; Zhang et al. 2025, "Stop Overvaluing Multi-Agent Debate"; Smit et al., ICML 2024).
B3 costs 2.4-3.5x B0, so "B3 beats B0" could be compute alone. Voting is also the strongest
improvement the literature supports within our rules (one model; mixing models is not allowed).

Disclosure: before these rules were written, partial accuracies of B0, B3 and B4 on the first 20 AVeriTeC
test claims had been looked at (B0 10, B3 12, B4 12). No B5, B0x3 or ENS result existed.

Systems (code: `bench/analyze.py`, `orchestrator/stages.py::_vote`; tests in `test_b4_improvements.py`, `test_bench.py`):
- **B0x3**: the single agent run 3 independent times per claim; majority of the three benchmark labels;
  if all three differ, the first run's. Failed repeats are skipped; with none left, the claim is wrong.
  About the same cost as one B3 run.
- **B5**: B4 + 3 independent Adjudicator verdicts on the same evidence and debate; majority label wins;
  if all differ, the first (guarded) verdict stands; a vote that asks for a recheck or cites invalid
  evidence abstains. AVeriTeC only (budget).
- **ENS**: majority of B0, B3 and B4's benchmark labels on each claim; if all differ, B4's. No new runs.

Tests (paired, exact two-sided McNemar on claims; the three primary tests Holm-corrected at 0.05):
1. **Primary: B0x3 vs B3**, pooled over FEVER + AVeriTeC (100 claims).
2. B4 vs B5 on AVeriTeC (50 claims).
3. ENS vs B4, pooled (100 claims).
Everything else (B0x3 vs B4/B5, per-dataset splits, cost, latency) is reported as descriptive.
Differences that don't survive correction are reported as directions with their counts, not as findings.

No change to any config, prompt, vote rule or test after this commit.

Runs: `DATASETS=averitec bash bench/run_final.sh` (adds B5 and B0x3 to the finished B0/B3/B4 runs) and
`DATASETS=fever bash bench/run_final.sh`; the pooled table is `bench/results/test/analysis_pooled.md`.

**B5 dropped (Dec 1, ~22:45), before any B5 run.** Reason: cost (~$2.75 of a tight budget) and expected
value. On the AVeriTeC test, B4's Adjudicator never overruled the debaters (B3: 4 times), so a vote on
the same evidence had almost nothing to change, and a small B4-vs-B5 difference couldn't be detected at
n = 50. Test 2 above is therefore not run; tests 1 and 3 stand as written.
