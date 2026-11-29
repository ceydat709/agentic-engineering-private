# Part 3: Retrieval and evaluation (Ceyda)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

You own where evidence comes from, the code checks that decide whether evidence can be cited, and the benchmark that produces the results table. Your biggest time risk is the FEVER corpus, so start on it first.

## Folders you own

```text
backend/rumor_mill/retrieval/
backend/rumor_mill/checks/
bench/
```

## Tasks

### Sat 11/28 – Sun 11/29: retrieval interface + corpus

- [ ] `retrieval/`: a `RetrievalAdapter` interface (`search(query)`, `open(doc_id)`, each passage carrying its location) and a scriptable fake. Push it Sunday, since Nicole's orchestrator calls it.
- [ ] Download the FEVER pre-processed Wikipedia pages. Keep them outside git (add the path to `.gitignore`).
- [ ] **Decide Sunday:** the index. Recommended: SQLite FTS5 over the full dump. (`rank_bm25` is too slow at about 5.4M pages. A subset built from gold evidence pages would leak answers.)
- [ ] Start building the index. It may take hours, so run it in the background.

### Mon 11/30: hard checks

- [ ] Quote match: the exact quote appears in the retrieved document (normalize whitespace only).
- [ ] Duplicates: canonical URL plus content hash.
- [ ] Dates: record publication date when known.
- [ ] Source availability: mark a missing source as unavailable.
- [ ] Citation validator: a citation must match an existing evidence ID and a passage in the retrieved document.
- [ ] Corroboration count: combine the Source Evaluator's independence ratings with your duplicate checks.
- [ ] `test_ac03_citations.py`: a fabricated quote and an unknown evidence ID never reach the verdict.

### Tue 12/1: real adapters (full app on fakes by evening)

- [ ] Web adapter for app runs: Tavily search + Trafilatura extraction. HTTP(S) GET only, and block localhost and private network addresses.
- [ ] FEVER adapter: passages keep the Wikipedia page ID and sentence ID, so the FEVER evidence score can be computed.
- [ ] B0: one agent with the combined first-pass limits of Research and Skeptic, plus citation validation.

### Wed 12/2: harness + smoke test

- [ ] `bench/adapters/`: load a FEVER sample; keep gold labels in a separate file that only the scorer reads.
- [ ] `bench/harness.py`: `--config B0..B3 --split dev|heldout --cap-usd --concurrency`. Run claims concurrently, save each finished run immediately, and stop at the cap.
- [ ] `bench/scorer.py`: label mapping (FR-30), accuracy, macro-F1, citation validity, FEVER evidence score.
- [ ] `test_ac08_leakage.py`: no gold-data markers in any model input, and the live search client is never called.
- [ ] `test_ac10_spend.py`: with a low cap and a fake cost meter, no run starts after the cap.
- [ ] Freeze the dev and held-out samples (stratified by label, kept separate).
- [ ] Run the smoke test with Nicole, once the team confirms the model and budget.

### Thu 12/3: benchmark

- [ ] **Start the held-out run in the morning** (target 40 FEVER claims × 4 configs, $13 cap).
- [ ] A script that regenerates the results table from the saved run records (AC-9). Commit the table.
- [ ] Short analysis for the demo: pre- and post-debate accuracy, harmful revisions, and cost per accepted run.
- [ ] State the deviations next to the table: FEVER only, the actual sample size, no reliability repeats.

### Fri 12/4

- [ ] Rehearse in the morning; present the results.

## You deliver to the others

| What | To | By |
|---|---|---|
| `RetrievalAdapter` interface + fake | Nicole | Sun 11/29 |
| Hard checks + citation validator | Nicole | Mon 11/30 |
| Web adapter | Nicole (for live app runs) | Tue 12/1 |
| Harness with spend cap | Nicole (smoke test) | Wed 12/2 |

## You need from the others

| What | From | By |
|---|---|---|
| `schemas.py` (`Source`, `Evidence`) | Nicole | Sun 11/29 |
| `FakeLLM` | Nicole | Sun 11/29 |
| `run_investigation(claim, config, retrieval)` | Nicole | Mon 11/30 |

## If you fall behind

If the orchestrator isn't ready Monday night, build the harness against a stub that returns canned results. If the full benchmark can't finish Thursday, report the runs that did finish and state the shortfall. As a last resort, present the smoke-test numbers labeled as a development sample.
