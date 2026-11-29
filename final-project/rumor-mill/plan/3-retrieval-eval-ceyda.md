# Part 3: Retrieval adapters and evaluation (Ceyda)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

Part 3 builds the real evidence sources and the benchmark. It needs two things from Part 1: the `RetrievalAdapter` interface with its fake (tonight), and `run_investigation` (Sunday). Hard checks and the citation validator moved to Part 1, so the orchestrator doesn't wait on this part.

**Update Sat night:** both hand-offs are on `main`: `retrieval/base.py` (interface; `fake.py` is a working example) and `run_investigation` (usage in the README). The web adapter goes in `retrieval/web.py` as a class `WebRetrieval()`; the API loads it when `RUMOR_MILL_RETRIEVAL=web`.

**Update Sun 11/29:** the harness and scorer are also done (`bench/harness.py`, `bench/scorer.py`, tests in `backend/tests/test_bench.py`; usage in the README). What's left for this part is the data: the corpora, the FEVER and AVeriTeC adapters, the claim/gold sample files, and running the benchmark. The harness loads `FeverRetrieval()` from `retrieval/fever.py` and `AveritecRetrieval(claim_id)` from `retrieval/averitec.py`; both must follow the one-sentence-per-line contract in `retrieval/base.py`.

The biggest time risk is the corpora, so start the downloads first.

## Folders

```text
backend/rumor_mill/retrieval/fever.py, averitec.py   (web.py is done)
bench/
```

## Sat 11/28 – Sun 11/29

- [ ] Start downloading the FEVER pre-processed Wikipedia pages and the AVeriTeC data + knowledge store, outside git.
- [ ] Build the FEVER index: SQLite FTS5 over the full dump (it takes hours; run it in the background). No subset from gold evidence pages.
- [ ] Check the AVeriTeC date rules and that the knowledge store can't surface the claim's own fact-check.
- [x] Web adapter: Tavily search + Trafilatura extraction, implementing `RetrievalAdapter`. HTTP(S) GET only, block localhost and private addresses. **Done by Nicole (Sun 11/29)** in `retrieval/web.py`, with offline tests in `tests/test_web_retrieval.py`. Not yet run against live Tavily (no key).

## Mon 11/30

- [ ] FEVER adapter: passages keep page ID and sentence ID.
- [ ] AVeriTeC adapter: per-claim knowledge store only.
- [x] `bench/harness.py`: `--config B0..B3 --dataset fever|averitec --split dev|heldout --cap-usd --concurrency`. Concurrent, saves each run as it finishes, stops at the cap.
- [x] `bench/scorer.py`: label mapping (FR-30), accuracy, macro-F1, citation validity, pre/post-debate change, harmful revisions, cost per accepted run.
- [x] Gold labels in a separate file only the scorer reads.
- [x] Tests: AC-8 leakage, AC-10 spend cap.
- [ ] Run the smoke test with Nicole once the model and budget are confirmed.

## Tue 12/1

- [ ] Freeze dev and held-out samples (stratified by label; 20 FEVER + 20 AVeriTeC minimum, more if the smoke test shows it fits).
- [ ] Start the held-out benchmark ($13 cap).
- [ ] FEVER official evidence score.

## Wed 12/2

- [ ] Finish the benchmark; reliability repeats (5 claims × 3 runs × B0 and B3).
- [ ] Official AVeriTeC score.
- [x] Results-table regeneration script (`bench.scorer --check`). Commit the real table once the benchmark has run (AC-9).

## Thu 12/3

- [ ] Analysis for the demo: what communication helped or harmed, with sample sizes. Rehearse.
