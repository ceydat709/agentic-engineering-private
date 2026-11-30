# Studio 11 Explanation

**Team:** gigglers-jnc
**Members:** Ceyda Topcu (ct3131), Jenna Cai (jyc2179), Nicole Pi (nip2106)

## Your workflow

AI coding tools and models: Claude Code (desktop app; headless CLI 2.1.332 for the retest), Claude Opus 5.5
Tasks: 25 (t01–t25), plus 3 retest cases run before and after one change

## Why

1. Times: how did you split each task into time with AI, reviewing and fixing?

Each task is a line range in one of our two Claude Code logs (`task_spans.csv`), and `times.py` walks the timestamped records in that range. Every gap between two neighbouring records goes to exactly one bucket, decided by the record that ends the gap:

- **Review:** the gap ends on a human prompt or a human answer to `AskUserQuestion`. That is us reading the output and deciding what to say next. We also add the gap from the task's last line to the next human prompt, which is reading the final answer. Each review gap is capped at 15 minutes, because the log cannot tell reading from being away (some gaps are overnight).
- **Fix:** the gap ends on an agent record, and it sits either in a turn opened by a fix prompt (we pointed out a defect, as at s1:168 or s2:110) or in a fix range (the agent finding and repairing a defect from an earlier commit, from the first line that shows it to the line where the fix passes, as s2:470–601 in t18).
- **AI:** every other gap that ends on an agent record, including the agent waiting on its own tools.

The agent repairing its own fresh mistake before committing stays in AI time: we count fixing only for something already committed or something we had to point out. Over the 25 tasks that gives 116.5 AI, 177.4 review and 12.7 fix minutes, a true time ratio of 2.63. Fix time is small because most defects were fixed inside later tasks (t15, t16, t18, t23), and because the teammate who found the `locate` bug did so outside any agent log. Review time depends heavily on the cap: nine capped gaps make 135 of the 177.4 minutes.

2. Claims: where did the agent's claims and the records disagree, and why?

The agent claimed success on 23 of 25 tasks (92%), and the records support 14 (56%). The nine disagreements are t01, t05, t06, t08, t09, t10, t13, t14 and t25 (`claims.csv`).

- **Tests on fakes (t05, t06, t08, t09, t10, t14):** each claim cites passing tests, and the tests did pass. But every one ran on fakes the agent wrote itself: a fake model, fake search, a fake store. Later commits had to fix the defects once real model output, real data files or a live site reached the code. The agent was reporting its checks honestly; the checks just could not see the real interface.
- **A guess reported as a fact (t10, t13, t14):** the agent said the AVeriTeC store was gated, from a 401 on a URL it had guessed, and repeated that in the plan. t14 is the sharpest case: asked to double-check its work, it wrote that no bugs turned up while three defects were in `main`.
- **Done, but not what we wanted (t01, t25):** the work was finished, but it broke a decision we had only said in chat. t01 made a branch we did not ask for, and t25 told us to confirm a demo date we had already settled.

So the claims were rarely false about what the agent ran. They were wrong about what that showed.

3. Failures: where did most failures start, and how do you know?

Most failures started at the harness layer, when the agent decided a task was done after checking it only against its own fakes. `fake-only-verification` covers 4 of the 11 failed tasks (t05, t06, t07, t08), and `commit-before-full-checks` (t11) is the same pattern: the commit came before a check that would have failed. Together that is 5 of 11. The next largest is `unverified-external-fact` (3 tasks, model layer), and the single root there is one 401 on a guessed URL.

We know because we read each failed task's trace from the start of its span and stopped at the first step that went wrong, not at the point where the defect showed up (`failures.md`). That first step is often far earlier than the symptom. t06's client was written at s1:762, its 43 fake tests passed at s1:835, and the strict-schema check only rejected it at s1:1065. t08's User-Agent was written at s1:1293, and Wikipedia's 403 came about 21 hours later at s2:1147. The contrast case supports the cause: t15 ran its adapter on all 30 real files before committing (s1:2381), and its code held.

4. Retest: why did you choose this change?

We chose a project `CLAUDE.md` rule, "verify against the real thing", because it targets the largest failure code, `fake-only-verification`, at the point where it started: the moment the agent decides it is done. The failures were not one bug a code change could fix. In each case the agent could have checked the real interface for free (OpenAI's documented schema rules, one real page, the data files on disk) and nothing in our workflow asked it to. The project had no `CLAUDE.md` at all, and an instruction file is how our team would actually roll the fix out. Its last line, about treating conclusions on external services as guesses, also reaches `unverified-external-fact`.

The retest showed 0 improved, 3 the same and 0 worse. The "before" runs already checked the real interfaces, so on these three cases the rule had no failure left to fix. c2 failed both times because passing needs a human decision, our contact URL, which no instruction can supply. We think the retest prompts, which name the interfaces, and the fresh context explain most of that (`results.md`, "What the traces could not show"). We can't tell from three cases whether the rule would have stopped the original failures.
