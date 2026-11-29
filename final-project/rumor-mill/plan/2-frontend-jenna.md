# Part 2: Frontend (Jenna)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

You own everything the audience sees in the demo: the claim input, the live evidence graph, the activity timeline, and the report. Until the backend runs (Tuesday), you build against the recorded fixture stream, so you never wait on anyone.

## Folders you own

```text
frontend/        Vite + React + TypeScript + React Flow
```

## Tasks

### Sat 11/28 – Sun 11/29: scaffold

- [ ] Set up Vite + React + TypeScript + React Flow in `frontend/`.
- [ ] Mirror the event types from `backend/rumor_mill/events.py` in TypeScript as soon as Nicole pushes it (target: Sunday).
- [ ] Write an event source that replays `backend/tests/fixtures/sample_run.jsonl` with delays, so it looks live.
- [ ] Build the activity timeline from those events: who did what, and when.
- [ ] Build the claim input box (text only).

### Mon 11/30: graph

- [ ] Build the graph state purely from events (the same function serves live runs and replay).
- [ ] Node types (FR-22): Claim, Agent, Source, Evidence, Assessment.
- [ ] Edge types: RETRIEVED, CONTAINS, SUPPORTS, REFUTES, CITES, CHALLENGES, REVISES.
- [ ] A source never connects to the claim directly; there is always an evidence node between them.
- [ ] Detail inspector: selecting a node or edge shows the passage and event metadata.
- [ ] Show excluded evidence (failed hard check) as greyed out, with the reason.

### Tue 12/1: connect to the real backend (full app on fakes by evening)

- [ ] Switch the event source to the SSE endpoint `GET /api/investigations/{id}/events`. On reconnect, resume from the last sequence number without missing or duplicating events.
- [ ] Start a run with `POST /api/investigations`, and add a cancel button (`POST /{id}/cancel`).
- [ ] Report view (FR-25): the verdict label, qualifications, uncertainty, and each citation with its source URL, title, publication date when known, retrieval time, exact quote, and passage location.
- [ ] Show warnings on weakly rated evidence.

### Wed 12/2: past runs + run states

- [ ] Reopen a past investigation (FR-23), rebuilding the graph and timeline from saved events.
- [ ] Clear UI states for `failed`, `cancelled`, and `inconclusive`, including what was missing.
- [ ] Never display an LLM confidence number as a probability (FR-10).

### Thu 12/3: polish

- [ ] Basic graph readability: layout, colors per agent, collapse source nodes.
- [ ] Fix bugs from the first real runs.
- [ ] Run Nicole's demo claims end to end in the UI.

### Fri 12/4

- [ ] Rehearse in the morning.

## You need from the others

| What | From | By |
|---|---|---|
| `events.py` + `sample_run.jsonl` | Nicole | Sun 11/29 |
| Running API with SSE | Nicole | Tue 12/1 |
| `GET /{id}/graph` and `/{id}/report` responses | Nicole | Tue 12/1 |

## If you fall behind

Cut in this order: collapsing source nodes, then the reopen-past-run list (keep reopening by ID), then report warnings. The live graph, the timeline, and the cited report are what the demo needs.
