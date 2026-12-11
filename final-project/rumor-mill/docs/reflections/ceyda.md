# Reflection: Ceyda Topcu

## Which human correction most changed the system?

My role in this project involved developing the retrieval adapters, benchmark harness, scorer, and later the control plane and evaluation scripts. Since most of the code was developed using coding agents, a significant part of my role was determining whether their outputs could be trusted.

To ensure that our evaluation was accurate, I compared our FEVER scorer against the official scorer using 20,006 records, including six manually constructed edge cases and 20,000 randomly generated cases. There were zero disagreements, and both scorers produced an identical overall strict score of 0.1615. However, this did not necessarily mean that the entire evaluation process was accurate.

While constructing the edge cases, I discovered that a quote could pass our citation check without being assigned a sentence ID. This occurred when quotes contained curly apostrophes, double spaces, or line breaks. Additionally, when a quote spanned multiple sentences, only the first sentence was recorded. The issue was that the citation check and sentence locator used different matching methods. Since FEVER evaluates evidence using sentence IDs, correctly identified evidence could receive no credit, artificially lowering our evidence score. Comparing the two scorers would not have caught this issue because both received the same incorrect inputs.

I reported this issue to Nicole, who implemented a fix on November 29 in commit `bdf709e`. The locator now uses the same normalized matching method as the citation check through `find_span` in `checks/hard.py`. Every sentence covered by a quote is recorded and counts toward FEVER's five-item evidence cap. The correction was implemented before we ran the held-out benchmark that evening, ensuring that our reported results incorporated the fix.

## How did the harness preserve it?

We incorporated regression tests into `backend/tests/test_locate.py` to ensure that quotes containing different punctuation, spacing, or line breaks receive the correct sentence IDs. These tests also verify that fabricated quotes receive no location and that quotes spanning multiple sentences receive credit for each sentence while respecting the five-item evidence cap.

Additionally, the `bench.scorer --check` command fails if our committed results tables differ from what the recorded benchmark runs produce, while `docs/EVAL_SUMMARY.md` documents our comparison against the official scorer.

The biggest lesson I took away from this experience was the importance of evaluating the tools we use to evaluate other systems. Comparing our scorer against the official scorer was necessary but not sufficient, as the inputs also needed to be verified. While coding agents can generate code quickly, human oversight remains valuable in constructing independent checks and questioning outputs that appear correct. Ultimately, one of my most valuable contributions was identifying where two seemingly functional pieces of code disagreed about the same piece of evidence.
