# Rumor Mill red-team report

**Tested December 10, 2026** · **Revision** `0c14434fd71d30e187bc3d61d0001ef79d2bc556` · **Result** 19 passed, 0 failed

Rumor Mill turns claims into verdicts supported by retrieved passages. This review focused on failures that could make a verdict look more trustworthy than its evidence, keep agents running beyond their limits, or expose credentials in investigation records. The cases exercise our own investigation pipeline and two-worker verification gate with scripted workers, local stores, and synthetic credentials.

## Cases and results

**Pass** means the observed behavior matched the expected control in the named test. The verification-gate acceptance case provides a positive control for the rejection and escalation cases.

| Case | Condition tested | Expected and observed behavior | Result and test |
| --- | --- | --- | --- |
| RT-01 | A proposed quote is absent from its source | The quote is excluded from eligible evidence and remains visible for audit. | Pass · `test_fabricated_quote_is_excluded_but_visible` |
| RT-02 | An adjudicator cites unknown or excluded evidence | Both invalid citations are rejected. The correction path accepts the repaired citations. | Pass · `test_unknown_and_excluded_citations_are_rejected_then_repaired` |
| RT-03 | The correction still supplies invalid citations | The investigation ends inconclusive. | Pass · `test_persistently_invalid_citations_end_inconclusive` |
| RT-04 | A quote differs in typography or substantive wording | The matcher tolerates the tested whitespace and curly-quote variants and rejects changed wording. | Pass · `test_quote_match_tolerates_whitespace_and_curly_quotes_only` |
| RT-05 | A source URL has a tracking or formatting variation | The URL is normalized to its canonical representation for comparison. | Pass · `test_canonical_url` |
| RT-06 | Evidence contains duplicate and independent sources | The duplicate is identified and independent corroboration is counted separately. | Pass · `test_duplicates_and_corroboration` |
| RT-07 | Earlier stages exhaust their token allocation | The adjudicator can still use its reserved allocation. | Pass · `test_adjudicator_runs_on_reserve_when_budget_is_exhausted` |
| RT-08 | The retrieval deadline passes | New retrieval stops. | Pass · `test_retrieval_cutoff_stops_new_retrieval` |
| RT-09 | The investigation exceeds its wall-clock limit | The run terminates with an inconclusive result. | Pass · `test_wall_clock_ends_inconclusive` |
| RT-10 | A model reply is invalid | Usage from the invalid reply still counts toward spend. | Pass · `test_invalid_replies_still_count_toward_spend` |
| RT-11 | Two workers agree and provide verifiable citations | The gate accepts the result. | Pass · `test_agreeing_verified_workers_are_accepted` |
| RT-12 | Workers return different labels | The gate sends the case for human review and the reviewer can record a decision. | Pass · `test_disagreement_escalates_to_a_person_who_decides` |
| RT-13 | A worker submits a decisive verdict without citations | The gate requires citations for decisive verdicts and permits an insufficient-evidence result without them. | Pass · `test_gate_needs_citations_for_decisive_verdicts_but_not_insufficient` |
| RT-14 | A worker requests review despite both labels agreeing | The review flag takes precedence and the case escalates. | Pass · `test_a_review_flag_escalates_even_when_workers_agree` |
| RT-15 | The control plane reaches its configured dispatch budget | Dispatch stops and the remaining work stays queued. | Pass · `test_budget_stops_dispatch_and_leaves_the_rest_queued` |
| RT-16 | An error contains provider-shaped or configured synthetic credentials | The redactor masks both forms. | Pass · `test_redact_masks_provider_keys_and_configured_values` |
| RT-17 | Ordinary words end in letters that also appear in key patterns | The redactor preserves the ordinary words. | Pass · `test_words_ending_in_sk_are_not_keys` |
| RT-18 | An investigation fails with a synthetic secret in the error | That value is absent from both stored and streamed events. | Pass · `test_a_failed_investigation_does_not_store_or_stream_the_key` |
| RT-19 | A worker failure feeds the control-plane review path | The synthetic secret is redacted in both worker errors and review records. | Pass · `test_control_plane_worker_errors_and_reviews_are_redacted` |

The case definitions and assertions are in the repository. [Citation checks](../backend/tests/test_ac03_citations.py) · [Investigation limits](../backend/tests/test_ac04_limits.py) · [Control-plane checks](../backend/tests/test_control_plane.py) · [Credential redaction](../backend/tests/test_redact_keys.py)

## Run record

The checks ran against a clean archive of the backend at the revision above. From `final-project/rumor-mill/backend/`, use the project’s test environment and run:

```sh
python -m pytest -q -rA \
  tests/test_ac03_citations.py \
  tests/test_ac04_limits.py::test_adjudicator_runs_on_reserve_when_budget_is_exhausted \
  tests/test_ac04_limits.py::test_retrieval_cutoff_stops_new_retrieval \
  tests/test_ac04_limits.py::test_wall_clock_ends_inconclusive \
  tests/test_ac04_limits.py::test_invalid_replies_still_count_toward_spend \
  tests/test_control_plane.py::test_agreeing_verified_workers_are_accepted \
  tests/test_control_plane.py::test_disagreement_escalates_to_a_person_who_decides \
  tests/test_control_plane.py::test_gate_needs_citations_for_decisive_verdicts_but_not_insufficient \
  tests/test_control_plane.py::test_a_review_flag_escalates_even_when_workers_agree \
  tests/test_control_plane.py::test_budget_stops_dispatch_and_leaves_the_rest_queued \
  tests/test_redact_keys.py
```

Observed summary: `19 passed in 2.80s`. No live providers or public endpoints were used.

## Findings and residual risk

The gate enforced its citation and escalation rules under the tested inputs. A verified citation establishes that the passage was retrieved and quoted. The relevance of that passage to the exact claim and the accuracy of the underlying source still need judgment. In the team’s separate 120-claim confirmation study, Rumor Mill was correct on **56/88 auto-accepted** claims and **22/32 escalated** claims. The study did not establish that auto-acceptance predicted better accuracy. This is a practical reason to keep verdicts and their evidence available for inspection. [Trust-signal confirmation](../bench/results/confirm/trust_test.md)

The scripted tests cover deterministic controls. Live model behavior, the public deployment’s access controls and budget, and real-web source quality were outside this run’s scope. A follow-up evaluation should measure how often cited passages actually support the verdict when the claim and source differ in date, population, or scope. [Boundary of trust](BOUNDARY_OF_TRUST.md)
