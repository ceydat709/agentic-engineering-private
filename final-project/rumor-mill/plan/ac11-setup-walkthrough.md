# AC-11: setup walkthrough

Acceptance criterion: a teammate who didn't write the setup steps follows the README on a clean checkout and runs an investigation, with no undocumented step.

**Who:** Jenna or Ceyda, not Nicole. **When:** Thu 12/3 at the latest. Record the result at the bottom and commit it.

## Before you start

- Use a fresh clone, not your working copy: `git clone <repo> rm-walkthrough && cd rm-walkthrough/final-project/rumor-mill`.
- Have Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+, and Google Chrome installed.
- Follow only what [README.md](../README.md) says. If you have to guess, look something up, or ask someone, that's a failure: write it down.

## Steps (tick each one; note the time it took)

- [x] Backend setup from the README; `.venv/bin/pytest -q` passes.
- [x] Backend API starts in keyless demo mode.
- [x] Frontend: `npm install`, `npm run dev`, the page opens at http://127.0.0.1:5173.
- [x] **Sample run** plays to a Refuted verdict with no backend errors.
- [x] Submit "The Great Wall of China is visible from space with the naked eye." and watch it reach a verdict live.
- [x] Reopen it from **Past investigations**; the graph and timeline come back.
- [x] Cancel a run partway through; it ends `cancelled`.
- [x] `npm test` and `npm run e2e` pass.
- [x] Benchmark on fakes: the README's `bench.harness` and `bench.scorer` example commands produce a results table.
- [ ] (Once keys exist) a real run with `RUMOR_MILL_LLM=openai` and `RUMOR_MILL_RETRIEVAL=web` reaches a verdict.

- [x] Run a **Two-worker check** job and confirm both workers report to the gate.

## Result

- December 2, 2026. Automated walkthrough on Jenna's Mac from a fresh clone of `3539766`.
- Backend setup and SDK import passed. Pytest reported 167 passing tests in 41 seconds.
- The documented API and Vite commands served ports 8000 and 5173. Chrome confirmed a completed investigation, cancellation, and a two-worker job accepted by the gate. The three Playwright tests passed in 21 seconds and covered sample playback, reopening, and the two-worker evidence link.
- The documented fake benchmark produced a table from 32 completed jobs. The separate FEVER dry run finished all 300 jobs at zero API cost.
- Setup observations. Start the backend before opening the browser to avoid a temporary proxy connection error. On this Mac, `npm install` rewrote platform metadata in the lockfile. No extra dependency or command was needed to complete the keyless workflow.
- Result. Keyless setup passed. The real OpenAI plus web retrieval walkthrough remains unverified in this checkout.
