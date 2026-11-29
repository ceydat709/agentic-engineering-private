# AC-11: setup walkthrough

Acceptance criterion: a teammate who didn't write the setup steps follows the README on a clean checkout and runs an investigation, with no undocumented step.

**Who:** Jenna or Ceyda, not Nicole. **When:** Thu 12/3 at the latest. Record the result at the bottom and commit it.

## Before you start

- Use a fresh clone, not your working copy: `git clone <repo> rm-walkthrough && cd rm-walkthrough/final-project/rumor-mill`.
- Have Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+, and Google Chrome installed.
- Follow only what [README.md](../README.md) says. If you have to guess, look something up, or ask someone, that's a failure: write it down.

## Steps (tick each one; note the time it took)

- [ ] Backend setup from the README; `.venv/bin/pytest -q` passes.
- [ ] Backend API starts in keyless demo mode.
- [ ] Frontend: `npm install`, `npm run dev`, the page opens at http://127.0.0.1:5173.
- [ ] **Sample run** plays to a Refuted verdict with no backend errors.
- [ ] Submit "The Great Wall of China is visible from space with the naked eye." and watch it reach a verdict live.
- [ ] Reopen it from **Past investigations**; the graph and timeline come back.
- [ ] Cancel a run partway through; it ends `cancelled`.
- [ ] `npm test` and `npm run e2e` pass.
- [ ] Benchmark on fakes: the README's `bench.harness` and `bench.scorer` example commands produce a results table.
- [ ] (Once keys exist) a real run with `RUMOR_MILL_LLM=openai` and `RUMOR_MILL_RETRIEVAL=web` reaches a verdict.

## Result

- Date / who:
- Clean checkout commit:
- Undocumented steps found (each one becomes a README fix):
- Pass / fail:
