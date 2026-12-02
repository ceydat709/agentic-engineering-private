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
- [ ] Freeze the FEVER test split (needs `data/fever/shared_task_dev.jsonl`), commit both splits **before** the B4 commit.
- [ ] Check every AVeriTeC test claim is in the knowledge store: `bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl --dry-run`.
- [x] B4 code + tests on fakes (Dec 1).
- [ ] `DRY_RUN=1 bash bench/run_final.sh` passes on a Mac (free rehearsal).
- [ ] Tune v3 on **dev** only: B3 vs B4 on the 10 AVeriTeC dev claims (~$0.70; Ceyda's Mac). Read failures with `bench/show_run.py`. Bump the prompt version for any change.
- [ ] Final run on the test split: `bash bench/run_final.sh` (FEVER index needed; expected ~$7, capped at $11). Send `test_runs.zip`, push `bench/results/test/`.
- [ ] Analysis of B0 vs B3 vs B4 on the test split; update findings and slides.
- [ ] If B4 wins, decide whether the live demo uses B4 (the API defaults to B3).
