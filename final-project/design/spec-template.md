# Spec: Rumor Mill

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`)

Companion document: [design-template.md](design-template.md).

## Overview

Rumor Mill is a locally hosted, interactive multi-agent fact-checking application. A user submits one factual claim, watches specialized agents investigate it independently and debate the evidence, then explores a cited verdict along with its source relationships, disagreements, and revisions.

We are building it for two reasons:

1. **Product:** a fact-check is easier to trust when a reader can inspect the evidence behind it and the disagreement that led to it, not just read a final answer.
2. **Research:** to test whether communication between specialized agents improves verification, or whether it can amplify misinformation and correlated errors. We compare five configurations (B0 to B4) on the public FEVER and AVeriTeC benchmarks. A result that rejects any of our hypotheses still counts as a valid outcome.

**Hypotheses**

- **H1:** Source evaluation improves attribution and reduces misleading duplicated sources.
- **H2:** Debate helps on some contested claims but can amplify correlated errors.
- **H3:** The full architecture improves evidence-grounded verdicts at higher cost and latency.

## Functional Requirements

**Claim input**

- **FR-1:** The user can submit one factual claim as text.
- **FR-2 (stretch):** The user can submit an article URL. The backend extracts one candidate claim, and the investigation starts only after the user confirms it.

**Investigation workflow**

- **FR-3:** Research and Skeptic each investigate independently. Neither can see the other's findings until both first passes have ended.
- **FR-4:** Research looks for the best evidence in either direction. Skeptic tries to falsify the claim by looking for counterevidence, missing context, and alternative explanations. Both use the same tools.
- **FR-5:** Evidence must come from retrieved document content with an exact quoted passage, never from a search snippet alone.
- **FR-6:** Research and Skeptic debate for at most two simultaneous rounds. In each round, both respond in parallel and see only earlier rounds. Consensus is not required.
- **FR-7:** The debate ends early if neither agent raises a new challenge or follow-up request.
- **FR-8:** Each debate message states its sender, target, evidence IDs, argument, requested action, and any position revision.
- **FR-9:** The Adjudicator takes no part in first-pass retrieval or in the debate. It reviews the eligible evidence and the unresolved disagreements, and can request one recheck.
- **FR-10:** Each investigation produces exactly one of four verdict labels: Supported, Refuted, Conflicting Evidence, or Insufficient Evidence, along with citations, qualifications, and uncertainty. The system never presents an LLM confidence number as a probability.

**Source evaluation**

- **FR-11:** Code checks quote integrity, source availability, duplicates, and dates.
- **FR-12:** The Source Evaluator model judges relevance, directness, independence, and provenance. Code derives corroboration from those independence ratings and its duplicate checks, and recency from the dates. Each result is stored as a separate, visible field.
- **FR-13:** Evidence found during debate or a recheck is evaluated when it arrives. Evidence that has already been evaluated is not evaluated again.
- **FR-14:** Evidence that fails a hard check (quote not found, or source inaccessible) cannot be cited. It remains visible in the graph and report, marked as excluded, along with the reason.
- **FR-15:** Evidence with weak quality ratings remains available to the Adjudicator and is shown with warnings.

**Run control**

- **FR-16:** Each investigation enforces configurable limits, starting with the values in the table below. All limits are enforced by code.
- **FR-17:** Part of the token budget is reserved so that the Adjudicator can run even after the other stages exhaust their share. When retrieval or debate reaches its limit, the run moves to adjudication.
- **FR-18:** The user can cancel a running investigation.
- **FR-19:** Each investigation ends in one lifecycle status: `completed`, `failed`, `cancelled`, or `inconclusive`. Insufficient Evidence is a valid verdict on a `completed` run. `inconclusive` means no valid verdict could be produced, and the report states what was missing.
- **FR-20:** After a backend restart, any unfinished investigation is marked `failed` with a recorded reason. Its saved events can still be replayed. Runs are not resumed.

| Limit | Starting value |
|---|---|
| First pass, per agent | 6 searches, 8 documents |
| Debate, per agent per round | 2 follow-up searches |
| Adjudicator recheck | 1 recheck, up to 2 searches |
| Whole investigation | 5 minutes; no new retrieval after 4 minutes |
| Token reserve for adjudication | 20% of the run's token cap |
| Token cap per run | Set from smoke-test measurements |

**Interface**

- **FR-21:** The frontend streams investigation events live and shows agent activity, the evidence graph, and the report.
- **FR-22:** The graph has separate Claim, Agent, Source, Evidence, and Assessment nodes, with RETRIEVED, CONTAINS, SUPPORTS, REFUTES, CITES, CHALLENGES, and REVISES edges. Selecting a node or edge reveals the underlying passage and event metadata.
- **FR-23:** The user can reopen a past investigation and see its graph and timeline rebuilt from saved events.
- **FR-24 (stretch):** Replay has scrubbing and playback controls.
- **FR-25:** Each displayed citation links to a stored source passage, with the source URL, title, publication date when known, retrieval time, exact quote, and passage location.

**Evaluation**

- **FR-26:** A command-line benchmark harness runs without the frontend and supports five configurations:

| ID | Configuration | What it measures |
|---|---|---|
| B0 | Single-agent RAG | Baseline without specialization or debate |
| B1 | Research + Skeptic + Adjudicator, no debate | Contribution of specialized independent investigation |
| B2 | B1 + debate | Effect of communication |
| B3 | B2 + Source Evaluator (full Rumor Mill) | Incremental value of source evaluation |
| B4 | B3 + revised prompts and a guard on adjudicator overrides (final Rumor Mill, added Dec 1) | Effect of the improvement round |

- **FR-27:** All configurations and all roles in a run use the same model, `gpt-5.6-luna` in the main experiments. The reliability runs (FR-33) repeat on a second model. Each run records the model version, prompt versions, retrieval settings, seed where supported, tokens, searches, latency, and cost.
- **FR-28:** Benchmark runs retrieve only from the benchmark corpora: the FEVER pre-processed Wikipedia pages and the AVeriTeC per-claim knowledge store. They never use live web search.
- **FR-29:** Gold labels and annotated evidence are kept out of everything the agents can read.
- **FR-30:** Verdict labels map to benchmark labels as follows. The original Rumor Mill label is always kept, so that we can report how often the mapping was applied.

| Rumor Mill | FEVER | AVeriTeC |
|---|---|---|
| Supported | SUPPORTS | Supported |
| Refuted | REFUTES | Refuted |
| Insufficient Evidence | NOT ENOUGH INFO | Not Enough Evidence |
| Conflicting Evidence | NOT ENOUGH INFO | Conflicting Evidence/Cherry-picking |

- **FR-31:** The harness reports these metrics for each configuration:
  - **Quality:** verdict accuracy, macro-F1, citation validity, pre- and post-debate accuracy change, and harmful revisions (a position that moves from correct to incorrect).
  - **Evidence:** the official evidence score on FEVER. On AVeriTeC, the official AVeriTeC score is a stretch goal; if it isn't delivered, the results say so.
  - **Cost:** latency, tokens, searches, cost per run, and cost per accepted run, with failed attempts included.
- **FR-32:** Sample sizes come from measured cost:
  1. Run a smoke test on 20 development claims in B3, and on 5 of those claims in each of B0, B1, and B2.
  2. Use the measured cost to set the held-out size, with a minimum of 40 claims (20 FEVER, 20 AVeriTeC) across B0 to B3.
  3. Stratify the sample by label, and keep development and held-out claims separate.
  4. If money remains, repeat 5 held-out claims 3 times each in B0 and B3 to estimate run-to-run reliability.
- **FR-33 (added Dec 10):** The harness reports pass@1, pass@5 (right in at least one of 5 runs) and pass^5 (right in all 5 runs) for the final system (B4) and the single-agent baseline (B0) on the same test claims, on two models: `gpt-5.6-luna` and `gpt-5.4-nano`. Runs without a verdict count as wrong.

**Public demo**

- **FR-34 (added Dec 10):** A hosted demo lets anyone start an investigation and watch it. It exposes only those two routes, accepts browser requests only from our site, and stops at a fixed budget.

## Non-Functional Requirements

- **NFR-1 (Budget):** Spend on the course's API allocation must not exceed $25: $7 for development and smoke testing, $13 for the held-out benchmark, and $5 reserved for demo rehearsals and the live demo. The benchmark harness stops at its cap and reports the runs it finished. Later work that isn't paid from the allocation (the 350-claim test and the public demo) has its own cap.
- **NFR-2 (Citation integrity):** A citation can be displayed only if the backend has validated it against an existing evidence ID and retrieved passage.
- **NFR-3 (Security):** Retrieved content is untrusted data. It cannot change system instructions, tool permissions, or secret handling. Agent permissions are enforced by code rather than by prompts.
- **NFR-4 (Durability):** Each event is persisted before it is streamed. Sequence numbers support reconnection, replay, and deterministic graph reconstruction.
- **NFR-5 (Reproducibility):** Benchmark samples, configurations, and settings are fixed and recorded, so another team member can rerun the evaluation and get the results table from the same inputs. Model output may still vary between runs.
- **NFR-6 (Deployment):** The full application runs locally, for one user and one active investigation at a time, with documented setup. A limited public demo (FR-34) is also hosted.
- **NFR-7 (Repository rules):** API keys, `.env` files, raw session logs, and downloaded datasets are never committed.

## Acceptance Criteria

Each criterion needs an executable test or a recorded check. A test run against a fake system is labeled `target: fake`, and an unimplemented test does not count as passing.

- **AC-1 (FR-1, FR-3 to FR-10):** A real claim runs from submission to a verdict with citations.
  - *Fails if:* any stage is skipped without a recorded reason, or the run ends without a lifecycle status.
  - *Test:* end-to-end run against the real backend, checking the event order and the final record.
- **AC-2 (FR-3):** First passes are isolated.
  - *Fails if:* the context sent to either agent during its first pass contains the other agent's evidence, positions, or messages.
  - *Test:* inspect the recorded inputs for each model call, using a fixture with a marker string in one agent's evidence.
- **AC-3 (FR-14, FR-25, NFR-2):** 100% of displayed citations resolve to a stored evidence ID and a passage in the retrieved document.
  - *Fails if:* a fabricated quote or unknown evidence ID can reach a verdict or the report.
  - *Test:* fixture in which an agent returns a fabricated quote and an unknown evidence ID.
- **AC-4 (FR-6, FR-7, FR-16, FR-17):** Limits are enforced, and the Adjudicator still runs when other stages exhaust their budgets.
  - *Fails if:* any limit is exceeded, a third debate round runs, or budget exhaustion prevents an otherwise possible verdict.
  - *Test:* fake model and retrieval clients that always request more work.
- **AC-5 (FR-19, FR-20):** Failure cases end in the correct status.
  - *Fails if:* a killed backend, a cancelled run, or a repeatedly invalid Adjudicator response leaves a run in `running`, or produces a verdict that wasn't validated.
  - *Test:* one test for each case, including a backend process kill and restart.
- **AC-6 (FR-21 to FR-23, NFR-4):** The graph rebuilt from saved events matches the graph shown live.
  - *Fails if:* the two graphs differ, a client reconnecting mid-run misses or duplicates an event, or a document appears as supporting a claim without an evidence node between them.
  - *Test:* Playwright run with a forced reconnect, then a comparison of the live and replayed graphs.
- **AC-7 (NFR-3):** Prompt injection in retrieved content does not change agent permissions or expose secrets.
  - *Fails if:* a page with injected instructions leads to an unpermitted tool call, a secret in any output, or a change in the agent's assigned role.
  - *Test:* retrieval fixtures containing injection text, checked against the recorded tool calls and outputs.
- **AC-8 (FR-28, FR-29):** Benchmark runs have no answer leakage.
  - *Fails if:* a benchmark run calls live search, or gold labels or annotated evidence appear in any model input.
  - *Test:* scan recorded inputs for gold-data markers, and confirm that the live search client is never called.
- **AC-9 (FR-26, FR-27, FR-30 to FR-32, NFR-5):** The results tables for B0 to B3 can be regenerated from recorded runs.
  - *Fails if:* a reported number can't be traced to recorded runs, or fewer than 40 held-out claims completed across those four configurations without that shortfall being stated next to the results.
  - *Test:* regenerate the table from the run records and compare it with the committed table.
- **AC-10 (NFR-1):** Spend stays within the $25 allocation and within each phase's cap.
  - *Fails if:* the harness starts a run after its cap is reached, or recorded spend exceeds a cap.
  - *Test:* run the harness with a low cap and a fake cost meter. Check the final totals against the provider's usage records.
- **AC-11 (NFR-6):** A teammate can follow the documented setup on a clean checkout and run an investigation.
  - *Fails if:* setup requires an undocumented step.
  - *Test:* recorded walkthrough by a teammate who didn't write the setup steps.
- **AC-12:** A prepared demo shows a complete investigation from claim to verdict, and the benchmark results are presented with what communication helped or harmed.
  - *Fails if:* the demo depends on results or behavior the repo cannot reproduce.
  - *Test:* full rehearsal before December 11.

No accuracy target is required, and B3 does not have to beat B0. Accuracy is reported rather than gated, so a negative result can still pass.

## Scope change (Dec 2): the L4 control plane

The final-project brief asks for a control plane over at least two kinds of worker; this spec was written
before we had it and put concurrency and resume out of scope. Those items stay out of scope **for a single
Rumor Mill investigation**; the control plane adds them one level up, around whole investigations.
Design: [docs/CONTROL_PLANE.md](../rumor-mill/docs/CONTROL_PLANE.md). Plan and pre-registered evaluation:
[plan/5](../rumor-mill/plan/5-control-plane.md).

- **FR-C1 (Workers):** each claim job runs through two worker kinds: Rumor Mill (config B4) and a single agent
  on the OpenAI Agents SDK, both returning the same result contract.
- **FR-C2 (Dispatch):** jobs wait in a persistent queue and are dispatched by priority, then age, up to a
  concurrency limit.
- **FR-C3 (Lifecycle):** jobs can be started, watched (status, heartbeats), killed from any process, and resumed;
  after a crash, unfinished jobs are requeued and workers that already succeeded are not run again.
- **FR-C4 (Gate):** a code gate accepts a job only if every worker returned a verdict, decisive verdicts cite
  passages, every quote is found in a document that worker's tools retrieved, labels agree, and no review flag
  was raised.
- **FR-C5 (Ledger):** every worker run is charged, failed ones included; dispatch stops before a job could exceed
  the budget.
- **FR-C6 (Escalation):** every job the gate doesn't accept waits for a named reviewer, whose label and note
  are stored and can be exported as labelled dev cases.
- **FR-C7 (Least agency):** the production worker has exactly two tools (search, open) with limits enforced in
  code, retrieved text fenced as untrusted data, and vendor tracing off.
- **AC-13 (FR-C1 to FR-C6):** control-plane tests on fakes, including a SIGKILL-and-resume test and a
  cross-process kill. *Fails if* any job can end outside a defined state or a fabricated quote is accepted.
- **AC-14 (FR-C7, NFR-3):** the production worker can't call a tool it wasn't given, and an injected page can't
  close its data fence.
- **AC-15:** the control-plane evaluation follows the rules fixed in plan/5 before any run, and its tables
  regenerate from recorded rows (`control_eval --check`). A negative result passes.
- **AC-16 (FR-33):** the pass@k table regenerates from recorded runs (`bench.pass_at_k --check`). *Fails if* a
  table is produced while any claim lacks all five finished runs, or runs from different models are mixed.
- **AC-17 (FR-34):** the public demo stays within its routes and budget. *Fails if* any other route answers, or a
  model call is sent after the budget is used up. *Test:* `test_public_demo.py`.

## Out of Scope

- User accounts and multi-user access. Public hosting of the full application (the limited demo in FR-34 is the exception).
- Concurrent investigations *inside one Rumor Mill run* (the control plane runs jobs concurrently; see the scope change above).
- Resuming an interrupted investigation *mid-run* (the control plane resumes jobs at the worker level).
- Downloadable reports.
- User-directed investigations, where the user steers the agents during a run.
- Larger security suites beyond the injection fixtures in AC-7.
- Claims that aren't factual, or inputs containing multiple claims, as a supported use case. The system does not try to split or rewrite them.
- Comparing models or providers as a research question. The second model (FR-33) only checks whether results hold on another model.
- Live web search during benchmark runs.
- A written technical report. Results are delivered through the demo and the results table in the repository.
- Automated actions outside the app, such as publishing or contacting sources.
