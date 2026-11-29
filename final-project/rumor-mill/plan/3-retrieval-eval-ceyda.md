# Part 3: Retrieval and evaluation (Ceyda)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

**Status (Sun 11/29):** the retrieval adapters, harness, scorer, and samples are built and on `main` (Nicole, over the weekend). What's left is the part that needs a person: getting AVeriTeC access, checking the scorers against the official ones, running the benchmark, and the analysis.

## Done

- [x] Web adapter (`retrieval/web.py`): Tavily + Trafilatura, private-address guard, offline tests.
- [x] FEVER: downloaded `wiki-pages.zip` and `shared_task_dev.jsonl` to `data/fever/` (gitignored). Index built on Nicole's machine: 5,396,106 pages in 8 minutes, 6.8 GB. **On your machine, download and build it again** (`python -m rumor_mill.retrieval.fever build`, see the module docstring).
- [x] FEVER adapter (`retrieval/fever.py`): exact titles, then title BM25, then all-terms text; median 1 ms per search; gold page in the top 5 for 18/19 sample claims. Documents are one sentence per line, so citations carry FEVER (page, sentence) IDs.
- [x] AVeriTeC adapter (`retrieval/averitec.py`): BM25 over one claim's knowledge store; drops the claim's own fact-check article, including archived copies. Tested on a fake store only.
- [x] Claims `data/averitec/dev.json` (500 claims, from the authors' GitHub repo).
- [x] Samples frozen (`bench/make_samples.py`, seed 4995): 10 dev and 20 held-out claims per dataset, label-stratified, disjoint; claims and gold in separate files.
- [x] Harness (`bench/harness.py`) and scorer (`bench/scorer.py`), with tests for leakage (AC-8), regeneration (AC-9), and spend caps (AC-10).
- [x] Claim dates: evidence recency in days, with a warning when a source was published after the claim.

## Left for you

- [ ] **AVeriTeC knowledge store.** It's on the gated Hugging Face dataset `chenxwh/AVeriTeC`: sign in, accept the terms, download the **dev** knowledge store, and unpack it so each claim is `<store>/<claim_id>.json`. Set `RUMOR_MILL_AVERITEC_STORE` to that folder and run one claim through the adapter. If the files' format differs from the adapter's docstring, fix the loader.
- [ ] **AVeriTeC date rule:** check whether the store can contain pages published after the claim date, and what the task allows. Today such sources get a warning but stay citable.
- [ ] **FEVER scorer:** `bench/scorer.py::fever_score` is a simplified FEVER score. Compare it with the official `fever-scorer` on a few records before reporting it.
- [ ] **Official AVeriTeC score** (stretch). Our output has no question-answer pairs; check whether the FAQ's question-less format can be scored.
- [ ] **Smoke test** (once the key works): `bench.harness` on `*_dev_claims.jsonl`, B3 on all 20, B0–B2 on 5 each, `--cap-usd` set. Then set the token cap and the held-out size from the measured cost.
- [ ] **Held-out benchmark** (Tue–Wed): all four configs on both datasets, then reliability repeats (5 claims × 3 runs × B0 and B3). Commit `runs.jsonl` and the scorer's results; `bench.scorer --check` must pass.
- [ ] **Analysis for the demo:** what communication helped or harmed (pre/post-debate accuracy, harmful revisions), with sample sizes. Note next to the results that the FEVER search tuning was checked on dev *and* held-out claims (see `fever.py`).
