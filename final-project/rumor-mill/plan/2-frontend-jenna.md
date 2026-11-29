# Part 2: Frontend (Jenna)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

Part 2 needs only two things from the rest of the team: the event contract and fixture (**on `main` now**), and the live API (Sunday). Until Sunday, build everything against the fixture.

## Folder

```text
frontend/        Vite + React + TypeScript + React Flow
```

## Inputs, ready now

- `backend/rumor_mill/events.py`: the envelope, all 17 event types, their payloads, and (in the module docstring) which nodes and edges each event creates.
- `backend/rumor_mill/schemas.py`: the types inside the payloads (`Evidence`, `Source`, `Verdict`, ...).
- `backend/tests/fixtures/sample_run.jsonl`: a complete run, one event per line, covering every event type: a duplicate source, an excluded quote, a debate challenge, a revised position, a failed agent message, a recheck, a rejected citation, and a final verdict.

**Update Sat night:** the live API already runs in keyless demo mode (see the README), so you can switch from the fixture to the real server whenever you like. Two additions to the contract: a `STATES` edge (agent → its assessment) and the `claim_extractor` role, which never appears in events. `GET /graph` returns the backend's reference graph, so you can compare against it.

## Sat 11/28 – Sun 11/29

- [ ] Vite + React + TypeScript + React Flow scaffold.
- [ ] TypeScript types for every event and payload (mirror `events.py`).
- [ ] A fixture player that replays `sample_run.jsonl` with delays, so it looks live.
- [ ] Graph built purely from events: Claim, Agent, Source, Evidence, Assessment nodes; RETRIEVED, CONTAINS, SUPPORTS, REFUTES, CITES, CHALLENGES, REVISES edges. A source never links to the claim directly.
- [ ] Activity timeline; detail inspector for nodes and edges; excluded evidence greyed out with its reason; warnings on weak ratings.
- [ ] Report view (FR-25): verdict, qualifications, uncertainty, and every citation with URL, title, date, retrieval time, quote, and location. Never show a confidence number as a probability.

## Mon 11/30

- [ ] Switch to the live API: start a run, SSE with resume on reconnect, cancel.
- [ ] Claim input by text, and by URL with a confirm step (FR-2).
- [ ] Graph filtering and grouping (by agent, stance, eligibility; collapse sources).
- [ ] Reopen past investigations (FR-23); clear states for failed, cancelled, and inconclusive runs.

## Tue 12/1

- [ ] Replay scrubbing and playback controls (FR-24).
- [ ] AC-6 Playwright test: a live run with a forced reconnect; the live graph must equal the graph replayed from saved events.

## Wed 12/2 – Thu 12/3

- [ ] Polish and bug fixes from real runs; run the demo claims end to end; rehearse.
