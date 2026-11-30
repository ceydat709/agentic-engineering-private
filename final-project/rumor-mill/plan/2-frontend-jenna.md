# Part 2: Frontend (Jenna)

Shared plan: [PLAN.md](../PLAN.md). Demo: Friday, December 4.

**Status (Sun 11/29):** the frontend scaffold is built and on `main` (Nicole, to keep things moving over the weekend). How to run it is in the [README](../README.md). What's left is making it demo-ready, which needs a designer's eye and real runs. **Real runs now exist** (Nov 29): open them in the app to see real graph sizes (held-out B3 runs: 3-16 evidence items, median 7.5; 2-13 documents opened, median 6.5).

## Done

- [x] Vite + React + TypeScript + React Flow app in `frontend/`; `/api` proxied to the backend.
- [x] TypeScript event types mirroring `events.py`.
- [x] Graph built purely from events (`src/graph.ts`), with a test that it matches the backend's `graph.py` exactly on the fixture. Claim, Agent, Source, Evidence, Assessment nodes; RETRIEVED, CONTAINS, SUPPORTS, REFUTES, CITES, CHALLENGES, REVISES edges, plus STATES (agent → its own assessment).
- [x] Timeline, inspector (passage, hard checks, ratings, warnings, source metadata), report (FR-25) derived from events.
- [x] Live SSE that resumes from the last event after a drop; cancel; past investigations (FR-23); failed, cancelled, and inconclusive states.
- [x] Claim input by text, and by URL with an edit-and-confirm step (FR-2).
- [x] Filters by agent, stance, excluded, and sources.
- [x] Replay scrubber and playback with speed control (FR-24); **Sample run** plays the fixture with no backend.
- [x] AC-6 Playwright test (`npm run e2e`, uses installed Chrome): a real mid-run disconnect; the live graph equals the saved graph and the reopened graph.

## Left for you

- [ ] **Look and feel for the demo.** Checked Nov 29 on a real held-out B3 run (AVeriTeC claim 354, 14 evidence items): it renders with no console errors and the report reads well, but the evidence column gets so tall that zoom-to-fit makes node text unreadable. That is the main thing to fix for the projector. The layout is a plain column layout (agents → sources → evidence → claim → positions). Make it readable on the projector: node sizes, spacing, colors, legend, a clear verdict card.
- [ ] **Grouping beyond filters:** collapse duplicate sources, group evidence by stance, or anything that keeps a 40-node graph readable.
- [ ] **Bug fixes from real runs** (the key works now): real agents produce longer quotes and more nodes than the fakes. To browse real runs without spending anything, point the API at a benchmark database in keyless mode: `RUMOR_MILL_DB=sqlite:///<copy of bench/runs/raw/heldout/averitec/runs.sqlite>` (ask Nicole for the file; work on a copy, since startup marks unfinished runs failed). "Past investigations" lists the newest 50 (`Store.list_investigations`).
- [ ] **AC-11 walkthrough:** follow [ac11-setup-walkthrough.md](ac11-setup-walkthrough.md) on a clean checkout (you or Ceyda, not Nicole).
- [ ] Run the demo claims end to end; rehearse Thursday.
