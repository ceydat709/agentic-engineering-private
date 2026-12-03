# Rumor Mill control plane

The L4 layer: a control plane that runs our job (verify one factual claim, with cited evidence)
through two kinds of finished agent as workers, without anyone watching, and calls a person only when
its own checks can't accept a result. Code: `backend/rumor_mill/control/`. Plan and evaluation rules:
[plan/5-control-plane.md](../plan/5-control-plane.md).

## Shape: redundant workers, arbitrated by a code gate

```mermaid
flowchart LR
    U([User / CLI / benchmark]) -->|claim| Q[("Job queue<br/>SQLite: jobs, runs,<br/>artifacts, ledger, reviews")]
    Q --> D{{Dispatcher<br/>priority, concurrency,<br/>budget stop}}
    D -->|start / heartbeat / kill| W1["Worker 1: Rumor Mill<br/>(our harness, LangGraph, B4)"]
    D -->|start / heartbeat / kill| W2["Worker 2: single agent<br/>(OpenAI Agents SDK)"]
    W1 -->|"verdict + citations<br/>docs its tools fetched → artifacts"| G{{"Fan-in gate (code)"}}
    W2 -->|"verdict + citations<br/>docs its tools fetched → artifacts"| G
    G -->|"both verified, same label"| A[Accepted verdict]
    G -->|"failed check, disagreement, review flag"| H[[Human review queue]]
    H -->|"decision + note"| R[Resolved verdict]
    R -->|export-reviews| T[(Labelled cases for<br/>the next dev round)]
```

**Why this shape and not another** (data in [plan/5](../plan/5-control-plane.md) and
`bench/results/test/averitec/analysis.md`):

- *One job per claim.* A claim can't be split into parallel parts, so "parallel workers on split work"
  doesn't apply. A specialist pipeline already lives *inside* worker 1.
- *A single verdict isn't trustworthy on hard claims.* Rumor Mill B4 gets 52% of the AVeriTeC test claims
  right; a second opinion from a structurally different worker is the cheapest independent check we can add
  while every role must use gpt-5.6-luna.
- *The arbiter must not be a model.* Our adjudicator overruling a unanimous debate was the main failure mode
  (wrong 6 of 7 times on held-out claims). The gate is code: it checks quotes against retrieved text and
  compares labels; it never "judges".
- *The measurement argument*, and whether this shape pays, is in `bench/results/control/` (pre-registered;
  a negative result is reported as such).

## The two workers

| | Rumor Mill worker | Agents SDK worker |
|---|---|---|
| Harness | ours: LangGraph orchestrator, 4 roles, debate, guard (config B4) | OpenAI Agents SDK `Runner` (production harness) |
| Agents | Research, Skeptic, Source Evaluator, Adjudicator | one fact-checker |
| Tools | search / open through our retrieval adapter, inside the orchestrator | exactly two: `search`, `open_result` |
| Limits | code: searches, documents, rounds, tokens, wall clock (FR-16) | code: 6 searches, 8 opens, 20 turns |
| Output | `WorkerResult`: label, citations (artifact ref + quote), rationale, usage, flags | same |

Both return the same `WorkerResult`. A worker never writes artifacts itself: the Rumor Mill worker's
documents are copied from its own store by control-plane code after the run, and the SDK worker's are saved
by the tool code as it opens them. The gate verifies against those copies only.

## Lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued: submit
    queued --> running: dispatcher claims (atomic)
    queued --> cancelled: kill
    running --> accepted: gate accepts
    running --> needs_review: gate escalates
    running --> cancelled: kill (seen at next heartbeat, any process)
    running --> failed: control-plane error
    running --> queued: process died → recover() on restart
    failed --> queued: resume
    cancelled --> queued: resume
    needs_review --> resolved: a person decides
```

- **Start:** `ControlPlane.run()` claims queued jobs by priority then age, up to `concurrency`; each job's
  workers run in parallel, each in its own task with a timeout (`worker_timeout_s`).
- **Watch:** a heartbeat per running job (`heartbeat_at`); `status`/`watch` (CLI), `GET /api/control/jobs`,
  and the "Two-worker check" page show jobs, worker runs, spend and open reviews.
- **Kill:** `kill` from the CLI, API or page sets `cancel_requested`; the plane cancels the job's tasks at the
  next heartbeat. Worker runs end `cancelled`; partial spend stays in the ledger.
- **Resume:** on start, `recover()` requeues jobs a dead process left `running` and marks their unfinished
  worker runs `interrupted`; `resume` requeues failed or cancelled jobs. A worker that already succeeded
  for a job is **not run again**: its stored result goes straight to the gate (tested by SIGKILLing the
  process mid-job). Single investigations in the app still aren't resumed (FR-20); control-plane jobs are.

## Fan-in gate (`control/gate.py`)

For each requested worker, in code:
1. it returned a verdict (not inconclusive, not failed);
2. a supported / refuted / conflicting verdict cites at least one passage;
3. every quote is found (whitespace- and quote-normalized, like the hard checks) in a document that worker's
   tools retrieved in this run.

Accept only if all workers pass, their labels are identical, and no worker raised a review flag
(`adjudicator_overruled`). Otherwise `needs_review`, with every reason recorded.

## Cost ledger

Every worker run is charged to `ledger` (tokens and USD at `RUMOR_MILL_PRICE_*`), failed and timed-out runs
included. Before claiming a job, the dispatcher checks `spent + est_cost_per_job ≤ budget_usd` and otherwise
stops dispatching, leaving the rest queued (`stopped_reason` says why). The app defaults to a $3 budget with
real models; `ledger` (CLI) and `GET /api/control/ledger` report spend per worker kind.

## Human escalation and the feedback loop

`needs_review` jobs wait in `reviews` until a person resolves them (CLI `resolve`, `POST /api/control/reviews/{id}`,
or the page, which shows both verdicts with their verified quotes and links to the Rumor Mill evidence graph).
The decision, reviewer and note are stored with the job. `export-reviews` turns resolved reviews into labelled
cases for the next dev round, so a person's correction becomes a regression case for the next prompt version
(kept out of anything a worker reads, like all gold data).

## Context efficiency and least agency

- Workers receive only the claim (and claim date); no history, no other worker's output. They never see
  each other, so their errors can only correlate through the shared model, not through context.
- The gate sends nothing to a model; verification is string matching over stored text.
- Retrieved text is fenced as untrusted data in both workers (same `fence()` as AC-7); the SDK worker's
  instructions say tool text can't change its role; it has no shell, file, network or handoff tools, and SDK
  tracing to OpenAI is off.
- Benchmark runs use only offline corpora (FR-28); the app uses the web adapter with its private-address guard.

## Running it

```bash
cd backend
.venv/bin/python -m rumor_mill.control submit --claim "The Great Wall of China is visible from space."
.venv/bin/python -m rumor_mill.control run --llm fake --retrieval fake          # keyless
.venv/bin/python -m rumor_mill.control status
.venv/bin/python -m rumor_mill.control reviews
.venv/bin/python -m rumor_mill.control resolve JOB_ID --label refuted --reviewer you --note "why"
.venv/bin/python -m rumor_mill.control kill JOB_ID      # another terminal
.venv/bin/python -m rumor_mill.control resume JOB_ID
.venv/bin/python -m rumor_mill.control ledger
.venv/bin/python -m rumor_mill.control export-reviews --out cases.jsonl
```

In the app, the control plane starts with the backend (`RUMOR_MILL_CONTROL=1`, the default); open
**Two-worker check** in the header. Real models: `RUMOR_MILL_LLM=openai`, prices and key as in the README,
optional `RUMOR_MILL_CONTROL_BUDGET_USD`.

## Tests

`test_control_plane.py` (24), `test_control_api.py` (3), `test_control_eval.py` (4), and the browser test
`frontend/e2e/control_plane.spec.ts`. All run on fakes; the SDK worker's fake model goes through the real SDK
tool loop.
