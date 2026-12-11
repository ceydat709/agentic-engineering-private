# Where failures start

Eleven of the 25 tasks failed or needed fixing (`verified_success = no` in `claims.csv`). For each one, we read its trace from the start of its span (`task_spans.csv`) and stopped at the first step that went wrong. That step can sit before the defect shows up, sometimes long before. Trace lines are line numbers in the uncompressed log.

| task | first failure | code |
|---|---|---|
| t01 | traces/s1.jsonl.gz:98 | unstated-team-convention |
| t05 | traces/s1.jsonl.gz:569 | fake-only-verification |
| t06 | traces/s1.jsonl.gz:762 | fake-only-verification |
| t07 | traces/s1.jsonl.gz:1072 | fake-only-verification |
| t08 | traces/s1.jsonl.gz:1293 | fake-only-verification |
| t09 | traces/s1.jsonl.gz:1449 | duplicated-logic-diverged |
| t10 | traces/s1.jsonl.gz:1531 | unverified-external-fact |
| t11 | traces/s1.jsonl.gz:1680 | commit-before-full-checks |
| t13 | traces/s1.jsonl.gz:2055 | unverified-external-fact |
| t14 | traces/s1.jsonl.gz:2154 | unverified-external-fact |
| t25 | traces/s2.jsonl.gz:1464 | unstated-team-convention |

| code | tasks | layer | probable cause | evidence |
|---|---|---|---|---|
| fake-only-verification | 4 | harness | The workflow counts a task as done once its tests pass, and every test ran on fakes: a fake model, fake search and a fake knowledge store. Nothing before the commit touched the real interface: OpenAI's strict-schema rules, a real model reply, or a real site's robot policy. The fakes were written by the same agent with the same assumptions, so they could not catch the gap. No API key existed then (an environment factor), but offline checks against the real interface were possible and were skipped. | traces/s1.jsonl.gz:569 (the loop drops a failed reply's usage; fakes never fail with usage), traces/s1.jsonl.gz:762 (client written; 43 fake tests pass at s1:835; the offline strict check at s1:1065 rejects two schemas), traces/s1.jsonl.gz:1072 (client parses the whole reply as one object; 5 of 10 real B0 runs fail at s2:485), traces/s1.jsonl.gz:1293 (User-Agent with no contact; tests use simulated HTTP, s1:1324; Wikipedia returns 403 at s2:1147). Contrast: t15 ran the adapter on all 30 real files before committing (s1:2381) and held. |
| unverified-external-fact | 3 | model | The agent concluded that the AVeriTeC store was gated from a 401 on a URL it had guessed (a dataset path for what is a model repository). It never checked the conclusion, and copied it into the plan twice, including in the "double check your work" task. | traces/s1.jsonl.gz:1531 (the guessed `/api/datasets/` URL; 401 at s1:1532), traces/s1.jsonl.gz:2055 (written into the plan as "getting AVeriTeC access"), traces/s1.jsonl.gz:2154 ("needs the gated knowledge store" during the re-check); retracted at s1:2275 |
| unstated-team-convention | 2 | spec | Decisions the human had made lived only in their head or in the chat, not in a file the agent reads. These were the team's no-branches rule and the settled demo date, where the course README said otherwise. The agent fell back on course defaults: it made a branch, and it raised the date again. | traces/s1.jsonl.gz:98 (`git switch -c fp-plan` unasked; the user objects at s1:168), traces/s2.jsonl.gz:1464 ("Confirm the demo date with staff"; the user objects at s2:1469). Once each decision was written to memory and PLAN.md, it stuck: no later task makes a branch. |
| duplicated-logic-diverged | 1 | model | `locate` re-implemented quote matching with exact search, while the hard check it is meant to agree with normalizes spacing and quote marks. The test fixtures held clean quotes only, so the gap stayed hidden until real model output. | traces/s1.jsonl.gz:1449 (`def locate` with exact matching), traces/s2.jsonl.gz:264 (the old `locate` returns no sentence on the new tests) |
| commit-before-full-checks | 1 | harness | The agent committed the frontend after the unit tests alone. The type check, which was part of the suite, ran only after the commit and failed on a config file the agent itself had added to `tsconfig`. | traces/s1.jsonl.gz:1680 (`"include": ["src", "vite.config.ts"]`), traces/s1.jsonl.gz:1934 (commit after `Tests 3 passed`), traces/s1.jsonl.gz:1951 (TS2591 after the commit) |

## Tasks with fix time whose own result passed

These six tasks have `fix_min > 0` but `verified_success = yes`. Their fix time repairs an earlier task's defect (see "Fix prompts and fix ranges" in `method.md`), so their first failure is that earlier task's, listed above. They are not counted again in the code counts.

| task | fix_min | fix starts at | repairs | first failure | code |
|---|---|---|---|---|---|
| t02 | 0.2 | traces/s1.jsonl.gz:168 | t01 | traces/s1.jsonl.gz:98 | unstated-team-convention |
| t12 | 0.6 | traces/s1.jsonl.gz:1950 | t11 | traces/s1.jsonl.gz:1680 | commit-before-full-checks |
| t15 | 1.6 | traces/s1.jsonl.gz:2206 | t10 (also t13, t14) | traces/s1.jsonl.gz:1531 | unverified-external-fact |
| t16 | 2.6 | traces/s2.jsonl.gz:110 | t09 | traces/s1.jsonl.gz:1449 | duplicated-logic-diverged |
| t18 | 4.3 | traces/s2.jsonl.gz:470 | t05, t07 | traces/s1.jsonl.gz:569 | fake-only-verification |
| t23 | 2.1 | traces/s2.jsonl.gz:1116 | t08 | traces/s1.jsonl.gz:1293 | fake-only-verification |
