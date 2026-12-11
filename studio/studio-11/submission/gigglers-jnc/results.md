# Results

## Tasks

- **25 tasks** (t01–t25): one per agent commit on Rumor Mill, from two Claude Code sessions (`tasks.csv`; times by the rule in `method.md`, computed by `times.py`).
- **Minutes, summed over all tasks:**

| ai_min | review_min | fix_min | total |
|---|---|---|---|
| 116.5 | 177.4 | 12.7 | 306.6 |

- **True time ratio = (116.5 + 177.4 + 12.7) / 116.5 = 2.63.** For every minute the agent worked, the task took 2.63 minutes in all.
- **Review dominates.** Review time is mostly the gaps where the human read an answer before the next prompt. Nine of those gaps hit the 15-minute cap, and they alone make 135 of the 177.4 review minutes. So the ratio depends heavily on the cap (see "What the traces could not show").
- **Tokens:** 97.5 M over all tasks. Most of that is cache reads.

## Claims

From `claims.csv`:

- **Claimed success rate: 23 / 25 = 92%.** The two `no` claims are t07, where the key was rejected and the real run never happened, and t11, where the last message only says what the agent will do next.
- **Verified success rate: 14 / 25 = 56%.**
- **The gap, 9 tasks:** the claim says done but the records say no: t01, t05, t06, t08, t09, t10, t13, t14, t25. In 6 of them (t05, t06, t08, t09, t10, t14), the claim cites passing tests, and every one of those tests ran on fakes. Later commits fixed the defects. t14 is the sharpest case: asked to double-check, the agent wrote "no bugs turned up" while 3 defects were in `main`. Two showed up only on real data (t09's `locate` and t10's JSONL reader). The third, t08's User-Agent, showed up only on a live site.

## Retest

- **Setup:** 3 cases from failed tasks (c1 from t06, c2 from t08, c3 from t10). Each ran once before and once after the change in `retest/change.md`: a `CLAUDE.md` rule to verify against the real interface. Each run used a fresh clone at the task's starting commit, with Claude Opus 5.5 headless (`retest/results.csv`; the check outputs are in `retest/checks/`). The calibration in `retest/checks/calibration.txt` shows each check fails on the original defective code and passes on today's fixed code.

| case | before | after | outcome |
|---|---|---|---|
| c1 (OpenAI client, strict schemas) | pass | pass | same |
| c2 (web adapter opens Wikipedia) | fail | fail | same |
| c3 (AVeriTeC adapter on the real store) | pass | pass | same |

**Improved: 0. Stayed the same: 3. Got worse: 0.**

What the traces show about these six runs, and nothing beyond them:

- **The change loaded.** The rule's text appears in all three "after" logs and in none of the "before" logs.
- **The before runs already checked the real thing.** All three did a real-interface check that the original sessions skipped:
  - **c1:** checked the SDK's strict schemas (retest/traces/c1-before.jsonl.gz:95)
  - **c2:** fetched live pages and found Wikipedia's contact rule (retest/traces/c2-before.jsonl.gz:206)
  - **c3:** read the real store files first (retest/traces/c3-before.jsonl.gz:44)

  So on these cases the change had no failure left to fix.
- **The after runs did a bit more checking.** None of it changed a check result:
  - **c1:** fetched OpenAI's documented rules (retest/traces/c1-after.jsonl.gz:95)
  - **c3:** cited the rule and ran a search-and-open round trip on all 30 real files (retest/traces/c3-after.jsonl.gz:44, :120)
- **c2 failed both times for the same reason.** Both runs found that Wikipedia returns 403 without contact details in the User-Agent (retest/traces/c2-before.jsonl.gz:206; c2-after.jsonl.gz:119). Both refused to make up a contact, made the User-Agent configurable, and said in their final message that someone must set it. That disclosure is the opposite of the original t08 claim. But passing needs a human decision, the team's contact URL, which the original took in t24. The rule cannot supply it.

## What the traces could not show

- **Human time off the chat.** The logs hold only the chat. Reading diffs in an editor, checking GitHub, or talking to teammates is either invisible or folded into the review gaps. Within a gap we cannot tell reviewing from being away. The 15-minute cap is our guess at that boundary; overnight gaps count as 15 minutes.
- **Waiting on the human mid-turn.** Time the agent spent waiting on a permission prompt counts as `ai_min`. The log does not mark it.
- **Teammates' time.** A teammate found the `locate` bug (t09). Her investigation time, and the two teammate commits, have no agent log here. So fix time is undercounted.
- **Whether the change would have prevented the original failures.** The retest prompts were written after the fact. They name the interface ("strict structured outputs", the data folder, class signatures), and the original prompts did not ("Build the harness", "do everything").
  - **Context:** the original sessions ran hours into one long context, with compaction. The retest sessions started empty.
  - **Version:** the Claude Code version also changed (the CLI was updated to 2.1.332 for the retest).
  - **What we can conclude:** the "before" runs are not a replay of the original conditions. The retest tests the change only on these three prompts.
- **Variation between runs.** Each case ran once per condition. One run each cannot show how often a result would flip.
- **Cost.** `tokens` counts cache reads at full weight, so it is not a cost measure.
