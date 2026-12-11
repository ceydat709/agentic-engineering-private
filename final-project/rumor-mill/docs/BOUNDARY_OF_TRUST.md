# Boundary-of-trust card: Rumor Mill control plane

*One page. What the system may do on its own, what it must ask about, what it must never do, and who answers
for it. Evidence links point at tests or committed results; "fake" means the test runs on scripted models.*

**Job:** verify one factual claim and return a label (supported, refuted, conflicting evidence, insufficient
evidence) with quotes from retrieved sources. **Workers:** Rumor Mill (our LangGraph harness, config B4) and a
single agent on the OpenAI Agents SDK. **Model:** gpt-5.6-luna for every role.

## May do automatically

- Accept a verdict, with no person involved, **only** when both workers return the same label, every
  supported / refuted / conflicting verdict cites a passage, every quote is found in a document that
  worker's own tools retrieved in this run, and no worker raised a review flag. *(gate tests, fake)*
- Search and open documents through the retrieval adapter: the web adapter (HTTP(S) GET only, private and
  local addresses blocked) in the app; offline FEVER / AVeriTeC corpora in benchmarks.
- Spend up to the configured budget (app default $3), charge every run including failures, and stop
  dispatching before a job that could cross it. *(budget test, fake)*
- Retry nothing on its own; requeue only work a crashed process left unfinished, reusing finished worker
  results. *(SIGKILL-and-resume test)*

## Must ask a person

- Every claim where the workers disagree, either worker fails or is inconclusive, a quote can't be verified,
  or Rumor Mill's adjudicator overruled both of its investigators. The job waits as `needs_review` with all
  reasons, both verdicts and their quotes; a named reviewer records the final label and a note.
- Raising the budget, re-running a failed or cancelled job (`resume`), or using a resolved review as a
  labelled dev case (`export-reviews`): these are human commands, never automatic.

## Must never do

- Publish, post, email or contact anyone; act outside the app (spec out-of-scope list).
- Give a worker any tool beyond search and open: no shell, files, network requests of its own, handoffs or
  write access to shared state. Artifacts are saved by tool code, not by the model. *(least-agency test)*
- Let retrieved text change a worker's role, tools or secrets: retrieved text is fenced as untrusted data.
  *(AC-7 suite and SDK injection test, fake)*
- Show a citation the gate or the validator could not match to a retrieved passage. *(AC-3, gate tests)*
- Use live search or see gold labels in benchmark runs. *(AC-8 scans)*
- Send traces to the SDK vendor (tracing off) or put keys in prompts, logs or the repository. Provider errors
  that echo a key are redacted before they are stored, streamed, shown or returned to a model.
  *(test_redact_keys.py)*

## Strongest evidence

- 31 control-plane tests (gate rules, kill from another process, SIGKILL recovery, budget stop, least agency,
  injection fencing, HTTP API) plus a browser test of the review page; the full backend suite passes.
- Every quote the gate accepts is re-checked in code against stored text; the arbiter is not a model.
- Measured on the frozen AVeriTeC test split (rules fixed in [plan/5](../plan/5-control-plane.md) before the
  run): the gate auto-accepted 30 of 50 claims and was right on 17 (57%, vs 52% for Rumor Mill alone);
  it escalated the 20 harder ones. Over 3 runs of 20 claims, it never put out a wrong label on its own for
  15 claims (pass^3 0.75). It caught a real misattributed quote. `bench/results/control/averitec/`.

## Highest unresolved risk

**Correlated errors make agreement a weak signal.** Both workers use the same model. On AVeriTeC test claims,
Rumor Mill's two investigators agreed after their first pass on 41 of 50 claims and were wrong *together* on
22 of those (B4); when they disagreed, the final verdict was right 6 of 9 times. On FEVER held-out claims
agreement was a good signal (B3: wrong together on 3 of 18 agreements). So on hard, real-world claims the gate can **accept a confidently wrong verdict that both
workers share**. Measured: **13 of its 30 automatic acceptances on AVeriTeC test claims were wrong**, mostly
"not enough evidence" or "conflicting" claims that both workers called refuted. Quote checks prove the text exists, not that it supports the label. Mitigations not built:
a worker on a different model, sampling accepted verdicts for human audit, and
a support check on each quote.

## Public demo

The public site is the one exception to localhost-only. It has no login, but it exposes only two routes (start an
investigation, read its events), runs without the control plane, and stops at a fixed budget: $9 of model calls and
400 searches. *(`test_public_demo.py`, fake)* The risk that remains: with no per-visitor limit, one person could use
up the budget.

## Accountable owner

Team gigglers-jnc. Control plane and evaluation: **Ceyda Topcu**. Rumor Mill worker and orchestrator:
**Nicole Pi**. Frontend and evidence graph: **Jenna Cai**. Whoever resolves a review is named on it and
owns that label.
