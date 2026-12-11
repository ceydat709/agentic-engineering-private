# Design Doc: Rumor Mill

Team: Nicole Pi, Jenna Cai, Ceyda Topcu (`gigglers-jnc`). 
Requirements: [spec-template.md](spec-template.md).

## Context and scope

Automated fact-checking has to do more than produce a label. A reader needs to see which sources were used, whether those sources are really independent, and where the evidence conflicts. Multi-agent designs could help through specialization and independent review, but agents that share a model and context can also share blind spots, and communication can spread an early mistake.

Rumor Mill is a local web application and an evaluation harness built on the same agent workflow. A user submits one factual claim. Two agents investigate it independently and debate the evidence, a Source Evaluator checks that evidence, and an Adjudicator issues a qualified verdict. The user watches this happen on a live evidence graph. Separately, the harness runs five configurations on FEVER and AVeriTeC to test what communication adds or harms.

Three constraints shape the design: a $25 API allocation from the course, demos on December 11, 2026, and a three-person team. Proposed ownership, which the team may change:

- **Nicole:** orchestration, API, state, debate protocol, and adjudication.
- **Jenna:** React interface, live graph, activity timeline, and report view.
- **Ceyda:** retrieval, source rubric, citation checks, benchmark adapters, baselines, and analysis.

## Goals and non-goals

**Goals**

- Produce verdicts in which every displayed citation resolves to a stored, retrieved passage.
- Make the investigation inspectable: agent activity, evidence, challenges, revisions, and disagreements.
- Keep first-pass investigations truly independent, so that debate effects can be measured.
- Bound every investigation by code-enforced limits, while still reserving enough budget to reach a verdict.
- Measure the effects of specialization, debate, and source evaluation separately, using reproducible runs on public benchmarks.

**Non-goals**

- Beating the single-agent baseline as a project requirement. The benchmark is meant to test that question, and a negative result is acceptable.
- Accounts, or public hosting of the full app (a limited public demo is the exception; see Security).
- Concurrency and resume inside one investigation (the control plane provides both at the job level; see below).
- Comparing models or providers as a research question. All roles in a run use one model, so that benchmark differences come from the architecture. The main experiments use `gpt-5.6-luna`; the pass@5 reliability runs repeat on `gpt-5.4-nano`.
- Live web search in benchmark runs.
- A written technical report.

## The actual design

Rumor Mill combines three organizational forms: a code-controlled **pipeline** of fixed stages, a **committee** of two independent investigators, and a **judge** that settles disagreement without forcing consensus. LangGraph controls the sequence and the limits. Agents decide what to search for, how to assess what they find, what to challenge, and whether to revise.

An investigation runs as follows:

1. **First pass.** Research and Skeptic run in parallel with separate contexts.
2. **Evaluation.** Code runs hard checks, then the Source Evaluator rates the evidence.
3. **Debate.** Up to two simultaneous rounds, with any new evidence evaluated as it arrives.
4. **Adjudication.** The Adjudicator issues a verdict, or requests one recheck and then issues it.
5. **Finish.** Code validates the citations, writes the verdict, and sets the lifecycle status.

**Main trade-offs**

- **Same model across roles:** this isolates the effect of architecture, but raises the risk of correlated errors. We reduce that risk by giving Research and Skeptic different goals and separate contexts, and we measure the overlap in their errors rather than assuming it away.
- **Simultaneous debate:** this avoids first-mover anchoring and requires no test of who speaks first, at the cost of less direct back-and-forth within a round.
- **Hard checks in every configuration:** citation validation runs in B0 through B4, because it is a product guarantee. B3's measured gain therefore reflects the Source Evaluator's judgment and independence checks, not the citation validator. Each configuration records its rejected citations, so that the validator's own effect stays visible.
- **No resume after a crash:** we accept the cost of rerunning an interrupted investigation in exchange for much simpler recovery, with no risk of repeating partial work.
- **Limited sample size:** the $25 budget means the held-out set may be as small as 40 claims. Small differences between configurations may not be meaningful, so results are reported with sample sizes and without broad claims.

### System-context diagram

This replaces the diagram in our earlier technical specification, which showed only Skeptic calling retrieval and only the Source Evaluator writing to SQLite.

```mermaid
flowchart TD
    User([User]) --> FE["React + TypeScript frontend<br/>Claim input, live graph, report"]
    FE -->|REST| API["FastAPI<br/>REST + SSE"]
    API -->|SSE: persisted events| FE
    API --> Orch["LangGraph orchestrator<br/>Stages, limits, validation<br/>(code)"]
    CLI["Benchmark harness<br/>(no frontend)"] --> Orch

    Orch --> R[Research]
    Orch --> S[Skeptic]
    Orch --> E[Source Evaluator]
    Orch --> A[Adjudicator]

    R --> Ret["Retrieval adapter<br/>(code)"]
    S --> Ret
    Ret -->|app runs| Web["Tavily + Trafilatura<br/>Live web"]
    Ret -->|benchmark runs| Corp["FEVER Wikipedia pages<br/>AVeriTeC knowledge store"]

    Orch -->|sole writer| DB[("SQLite<br/>Events, sources, evidence")]
    API -->|read| DB
    R & S & E & A -.->|model calls| LLM["OpenAI API<br/>gpt-5.6-luna"]
```

Agents return structured output to the orchestrator. Only orchestrator code writes to SQLite, after Pydantic validation, which gives every event a single sequence and one point of validation. The Source Evaluator and Adjudicator get evidence from the orchestrator, and they have no search tool. An Adjudicator recheck is carried out by orchestrator code.

**Task graph.** What depends on what. Debate needs both first passes, and the verdict needs evaluated evidence.

```mermaid
flowchart LR
    C[Confirmed claim] --> R[Research first pass] & S[Skeptic first pass]
    R & S --> H[Hard checks + evaluation]
    H --> D[Debate rounds]
    D -->|new evidence| H
    H --> A[Adjudication]
    D --> A
    A -->|at most one recheck| H
    A --> V[Validated verdict and report]
```

**Control graph.** Who decides what runs next. Code makes all of these decisions.

```mermaid
flowchart TD
    O{{Orchestrator code}} -->|"start in parallel, await both"| R[Research] & S[Skeptic]
    O -->|"evaluate new evidence"| E[Source Evaluator]
    O -->|"start round, stop at 2 or when no new requests"| D[Research + Skeptic round]
    O -->|"start, allow one recheck"| A[Adjudicator]
    O -->|"stop new retrieval at limits"| X[Move to adjudication]
```

**Communication graph.** Who can see what. No agent messages another directly: every route runs through the orchestrator, which enforces visibility.

```mermaid
flowchart LR
    R[Research] -->|"first pass: not shared with Skeptic"| O{{Orchestrator}}
    S[Skeptic] -->|"first pass: not shared with Research"| O
    O -->|"after both finish: evidence IDs, positions, ratings, earlier rounds"| R & S
    O -->|"evidence and provenance"| E[Source Evaluator]
    E -->|"field ratings and warnings"| O
    O -->|"eligible evidence, ratings, debate, open disagreements"| A[Adjudicator]
```

Messages refer to evidence by ID and don't restate it in place of the source. This keeps a retold summary from dropping unknowns or overstating a claim.

**Code or model for each control decision**

| Decision | Who decides |
|---|---|
| Which query to run or document to open next | Research or Skeptic model |
| Whether a quote appears in the document | Code |
| Whether two records are duplicates | Code (canonical URL and content hash) |
| Whether a source is relevant, direct, independent, or credible | Source Evaluator model |
| How many independent sources corroborate a piece of evidence | Code, from the model's independence ratings and code's duplicate checks |
| When a stage starts, and when a limit stops it | Code |
| Whether to challenge or revise a position | Research or Skeptic model |
| Whether to request a recheck, and which verdict label applies | Adjudicator model |
| Whether a verdict can be accepted (schema, known labels, valid citations) | Code |
| Lifecycle status | Code |

**Delegation contracts**

```text
contract: first-pass-research
from: orchestrator, to: research
input: claim, limits
observes: claim, its own search results and documents, its own history
output: evidence candidates with exact quotes, position, open questions
writes: nothing directly; orchestrator stores validated output
limits: 6 searches, 8 documents
failure: report gaps; never guess. Run continues with the gap recorded.

contract: first-pass-skeptic
same as first-pass-research, with goal: try to falsify the claim
output: counterevidence candidates, challenges to assumptions, position

contract: evaluate-evidence
from: orchestrator, to: source-evaluator
input: evidence not yet evaluated, its source records, hard-check results
output: relevance, directness, independence, provenance ratings and warnings
tools: none
limits: covers only new evidence
failure: evidence stays unrated and is shown with a warning

contract: debate-round
from: orchestrator, to: research and skeptic (in parallel)
input: all evidence and ratings so far, earlier rounds, own position
output: sender, target, evidence IDs, argument, requested action, position revision
limits: 2 rounds; 2 follow-up searches per agent per round
failure: invalid message gets one repair attempt, then is dropped and recorded

contract: adjudicate
from: orchestrator, to: adjudicator
input: eligible evidence, ratings, debate, unresolved disagreements, excluded-item list
output: verdict label, citations, qualifications, uncertainty; or one recheck request
tools: none; orchestrator runs any recheck (up to 2 searches)
limits: 1 recheck; reserved 20% of the run's token cap
failure: invalid verdict gets one repair attempt, then run ends as inconclusive
```

**Failure handling**

- **One first-pass agent fails:** the run continues without debate, and the report states which role is missing.
- **Both first-pass agents fail:** the run ends as `inconclusive`.
- **A source goes missing:** the source is marked unavailable, and its evidence can't be cited.
- **Retries:** only the tool and model clients retry transport failures, up to twice, with backoff, and only on read calls. Agents get one repair attempt for invalid output. No other layer retries, which keeps one failing tool from multiplying calls.
- **Restart:** on startup, any investigation still `running` is marked `failed` and an event records why. Benchmark claims interrupted this way are rerun from scratch, and their earlier cost still counts.

**Benchmark configurations** change one thing at a time, using the same model, retrieval adapter, and corpus:

- **B0:** one agent with the same total first-pass retrieval limits as Research and Skeptic combined, plus code citation validation.
- **B1:** Research, Skeptic, and Adjudicator.
- **B2:** B1 plus debate.
- **B3:** B2 plus the Source Evaluator.
- **B4 (added Dec 1):** B3 plus revised prompts (v3.1) and a guard against the Adjudicator overruling investigators who agree. This is the final system.

The harness calls the same graph as the app and swaps the retrieval adapter. It maps our evidence onto each benchmark's format: FEVER evidence is a Wikipedia URL and sentence ID, so passages must carry that location. AVeriTeC's official format is question-answer pairs, though its FAQ allows omitting the question field. That may make the official AVeriTeC score cheap to attempt as a stretch goal.

### APIs

| Endpoint | Purpose |
|---|---|
| `POST /api/investigations` | Start an investigation from a confirmed claim |
| `GET /api/investigations/{id}` | Status and summary |
| `GET /api/investigations/{id}/events` | SSE stream; reconnects from the last sequence number |
| `GET /api/investigations/{id}/graph` | Graph rebuilt from events |
| `GET /api/investigations/{id}/report` | Verdict, citations, disagreements, and excluded evidence |
| `POST /api/investigations/{id}/cancel` | Cancel a running investigation |
| `POST /api/claims/extract` (stretch) | Extract one candidate claim from a URL for the user to confirm |

Starting an investigation while another is running returns a conflict error.

Every event uses the same envelope: `sequence`, `investigation_id`, `event_type`, `agent_id`, `timestamp`, `payload`.

### Data storage

SQLite through SQLAlchemy, in a local file that isn't committed.

- **Events:** an append-only log, and the source of truth for the timeline, graph, and replay.
- **Sources:** URL or benchmark document ID, title, publication date when known, retrieval time, availability, and a content hash, so a reviewer can tell which version of a source was used.
- **Evidence:** ID, source ID, exact quote, passage location, the agent that retrieved it, hard-check results, ratings, and eligibility.
- **Investigations:** claim, status, and verdict, plus run metadata such as limits and token use.
- **Benchmark runs:** configuration, claim ID, sample split, model and prompt versions, retrieval settings, seed where supported, raw and mapped labels, metrics, and cost.

LangGraph's typed state holds `investigation_id`, `claim`, `original_url`, `evidence_ids`, `agent_assessments`, `debate_messages`, `open_questions`, `debate_round`, `search_count`, `verdict`, and `status`. It is working memory for a run. Canonical sources and evidence are stored separately from agent messages, and agents refer to them by ID.

Benchmark gold labels live in a separate file that only the scorer reads. Datasets and corpora stay outside version control, using a `.gitignore` in the team folder where the course's patterns don't already cover them.

### Code and pseudo-code

The novel part is how the orchestrator bounds the debate and always reserves budget for a verdict:

```text
run first_pass(research), first_pass(skeptic) in parallel, with isolated contexts
evaluate(new_evidence)                         # hard checks, then model ratings

if both first passes failed: end as inconclusive
if both first passes succeeded:
    for round in 1..2:
        if non_reserved_budget_empty or past_retrieval_deadline: break
        messages = run_round(research, skeptic)  # parallel; each sees earlier rounds only
        record(messages)
        evaluate(new_evidence)
        if no new challenges or follow-up requests: break

result = adjudicate(eligible_evidence, ratings, debate)   # uses the reserve
if result.requests_recheck and reserve_allows:
    run up to 2 searches; evaluate(new_evidence)
    result = adjudicate(..., recheck_allowed=false)

if result is valid and every citation resolves: save verdict; status = completed
else: status = inconclusive; report what is missing
```

### Control plane (added Dec 2)

Around whole investigations sits an L4 control plane (`backend/rumor_mill/control/`): each claim becomes a job
that runs through two worker kinds, Rumor Mill (B4) and a single agent on the OpenAI Agents SDK. A persistent
SQLite queue dispatches jobs by priority under a concurrency limit and a budget; heartbeats, kill, crash
recovery and resume manage the workers; a code gate at fan-in accepts a verdict only when both workers' quotes
are found in what their own tools retrieved and their labels agree; everything else waits for a named
reviewer. The shape (redundant workers arbitrated by a code gate) follows from our results: a single verdict is
unreliable on real-world claims, and our model adjudicator was the main failure point, so the arbiter is code.
Full design, diagrams and lifecycle: [docs/CONTROL_PLANE.md](../rumor-mill/docs/CONTROL_PLANE.md).

## Alternatives considered

- **Single strong agent:** the simplest and cheapest design, and often the right place to start. It can't test our research question or keep investigators independent. We keep it as baseline B0 instead of discarding it.
- **Free-form agent conversation:** more autonomous, but cost and turn counts are harder to bound, and it is harder to tell which interaction caused a result. Fixed stages with autonomy inside them give us both measurable ablations and agent judgment.
- **Advocate vs. opponent roles:** a clearer contrast and a good demo, but assigned sides could push agents toward one-sided evidence. We chose neutral vs. falsifying goals.
- **Alternating debate turns:** gives more direct rebuttal, but adds first-mover bias to the pre- and post-debate measurements we want to make.
- **Majority vote instead of an Adjudicator:** cheap and simple, but two agents can't form a majority, and a vote hides why they disagree. The Adjudicator can also report a conflict rather than force a winner.
- **Model-only source evaluation:** simpler, but it pays for checks code can do exactly, and a model can get them wrong. We split the work: code for exact checks, the model for judgment.
- **Agents writing directly to the store:** more autonomy, but makes sequence numbers, validation, and replay harder to guarantee. We use a single writer.
- **Resuming from checkpoints:** saves money after failures, but needs more testing and risks repeating work. Failing the run and replaying its history is enough for a local app.
- **Live web search in benchmarks:** closer to real use, but less reproducible, and it can surface the fact-check article a claim came from. The trade-off is that benchmarks don't directly test the live search path.
- **WebSockets instead of SSE:** two-way communication isn't needed, because user commands use REST. SSE is simpler and reconnects naturally by sequence number.
- **Cytoscape.js instead of React Flow:** stronger layouts and better for large graphs, but custom React node UIs take more work. Filtering and grouping should keep our graphs manageable.
- **A model judge at the control plane's fan-in:** could weigh two verdicts, but our adjudicator overrode both
  debaters 7 times on held-out claims and was right once. The gate is code: quote checks and label agreement,
  with people deciding the rest.
- **Parallel split work or a specialist pipeline as the L4 shape:** a claim is one indivisible job, and the
  specialist pipeline already lives inside the Rumor Mill worker, so redundancy plus a gate is the shape that adds
  an independent check.
- **Postgres instead of SQLite:** unnecessary for one local user and one active investigation.

## Cross-cutting concerns

**Security**

- Retrieved pages are untrusted data, and text in a page or peer message can't grant authority. Content is passed to models as clearly delimited data.
- Permissions are enforced by code. Each agent gets only the tools its role needs, the Source Evaluator and Adjudicator have no search tool, and no agent has write tools or access to secrets.
- Page fetching allows only HTTP(S) GET requests and blocks local and private network addresses, so a retrieved link can't reach services on the user's machine.
- The backend binds to localhost, because the app has no authentication. The public demo is a limited exception: it serves only two routes (start an investigation, stream its events), leaves out the control plane, and keeps its budget ledger on disk so a restart can't reset it.
- API keys come from environment variables and are never committed or sent to agents.

**Privacy**

- Claims and retrieved content are stored only in local SQLite, but they are sent to OpenAI and, for app runs, Tavily.
- Raw session logs and datasets aren't committed. The app isn't meant for sensitive claims.

**Answer leakage**

- Gold data stays out of reach of the agents, and benchmark runs have no live search. Tests scan recorded model inputs for gold-data markers.

**Hallucinated citations**

- A citation must match an existing evidence ID and a passage in the retrieved document. Otherwise the validator rejects it before display.

**Observability**

- The event log records each agent action, tool call, evidence item, challenge, revision, limit reached, and failure, linked by evidence ID.
- Each run records tokens, searches, latency, and cost, so we can report cost per accepted run with failed attempts included. Component completion isn't counted as success: a run succeeds only if it passes its acceptance checks.

**Cost**

- The harness tracks spend against phase caps ($7 development and smoke testing, $13 held-out benchmark, $5 demo) and stops at the cap. Live search uses Tavily's free tier, and only in app runs.
- At the 40-claim minimum, $13 buys 160 runs, an average of about 8 cents per run. The smoke test will show whether that's realistic.

**Interface scale**

- Graph overload is handled by filtering, grouping, a detail inspector, and separate source and evidence nodes.

**Questions that were open at first, and their answers**

- **Budget:** the team key had a full $25 allocation. The 350-claim test ran on a team member's own key after it ran out.
- **Cost overrun:** it didn't happen. The 190 held-out and repeat runs cost $3.71 against the $13 set aside.
- **Token cap:** 300,000 tokens per run. The largest smoke-test run used about 200,000.
- **AVeriTeC dates:** the knowledge store already applies the claim-date cutoff, so no code change was needed.
- **FEVER and AVeriTeC scorers:** both are implemented. The FEVER score was matched against the official scorer on 20,006 records.
- **Course requirements:** no written report is needed. The submission is the repository, a demo video, a red-team report and a self-assessment.
