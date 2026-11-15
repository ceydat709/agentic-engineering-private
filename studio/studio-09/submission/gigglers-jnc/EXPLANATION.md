# Studio 09 Explanation

**Team:** gigglers-jnc
**Members:** Nicole Pi, Ceyda Topcu, Jenna Cai

## Your system in Harbor

Agent file: `agent.py`
Model selected and approved for smoke testing: OpenAI `gpt-5.6-luna` for all roles.
Final evaluation model: OpenAI `gpt-5.6-luna` for every agent role (planner,
six researchers, writer), passed with `-m gpt-5.6-luna`; fixed course judge
`gpt-5.5` (API response model `gpt-5.5-2026-04-23`). Harbor 0.25.0, Docker,
`-k 5 -n 2 -r 0`, job `studio06-eval`
(`4ac8dd29-d6ad-43db-93ed-c05a5581d595`), run 2026-11-15.

## Why

1. Harness: how did you connect your system to Harbor?

   `TeamAgent` extends Harbor 0.25.0's `BaseInstalledAgent`. Its installation
   uploads only `common.py`, `multi_agent.py`, the new `run.py`, and
   `requirements.txt` to `/installed-agent/` and installs the dependencies.
   The execution method shell-quotes the Harbor question and model and invokes
   the new CLI. The CLI calls our existing Studio 06 `run_multi`: one planner,
   six parallel web-search researchers, and one writer. All roles receive the
   selected model. It saves the report with source links to `/app/answer.md`
   and usage to `/app/usage.json`; the adapter reports token counts to Harbor.
   Credentials arrive through scoped environment variables. No question keys,
   tests, solutions, or submission evidence are uploaded to the agent.

   Changes to copied code: `agent_template.py` was implemented as `agent.py`;
   the copied `common.py` reads the selected model from `STUDIO09_MODEL` and
   removes the unused Studio 06 fixed-task loader, which assumed repository
   directory depth and failed in the sandbox;
   `system/run.py` replaces fixed Studio 06 task selection with an arbitrary
   question CLI. `multi_agent.py` and its prompts are unchanged. The original
   trace does not include tool inputs/results, so we omit the optional judge
   trace and accept the course's unscored tool-efficiency default. The copied
   judge, rubric, and task template are unchanged. Four offline tests passed. The real Docker smoke job `adapter-smoke-v2`
   completed both course sample questions with reward 1 and no execution errors
   in 2 minutes 49 seconds. Curated results are in `eval/smoke/`; these are
   setup evidence, not the final question set or final evaluation metrics.

2. Questions: how did you choose the questions and their answers?

   We wrote ten original questions, `q01`–`q10`, on 2026-11-14; neither course
   sample question is reused. Each asks for one known answer that the judge can
   check: six names (q01, q02, q06, q07, q08, q09), one number (q03), and three
   dates (q04, q05, q10). No two questions share an answer. All ten cover
   events from March to November 2026: the Turing Award announcement, Artemis
   II, the Fed chair change, the World Cup final, the Fields Medals, the Python
   3.15.0 release, the Nobel physics prize, the October FOMC meeting, Apple's
   fiscal-year results, and the Booker Prize. They are recent enough that our
   system has to search instead of answering from memory, but each one is now
   settled, so the key will not change before grading. Where a question could
   be read two ways, the wording pins it down: q03 names the twelve months
   ended September 26, 2026; q04 asks for the date in US local time, since the
   8:07 p.m. EDT splashdown on April 10 was already April 11 in UTC; and q09
   says "announced in March 2026 (the 2025 award year)" because ACM labels that
   award 2025.

   Most questions also have a plausible wrong answer that a quick search could
   return, and the pass rule names it and fails it. For q05, python.org's
   3.15.0rc2 page scheduled the final release for 2026-10-01, the rc3 page then
   postponed it a week for last-minute lazy-import release blockers, and the
   3.15.0 release page lists Oct. 9, 2026. q03 fails the September-quarter
   revenue ($114.5 billion) and the fiscal 2025 total; q02 fails the
   International Booker winner; q06 and q10 fail dissenters from other meetings
   and dates other than the oath of office. The rules also accept reasonable
   variants: q03 accepts $478.3–479.3 billion, which covers the exact $478,834
   million in Apple's statement of operations and the CFO's rounded "$479
   billion"; q08 accepts "Wang Hong"; and q04 accepts April 11 only when it is
   labelled UTC. The two-name answers (q06, q09) need both names and no others.
   Details the question does not ask for, such as affiliations, vote counts, or
   the minute of a goal, are never required.

   Every source URL is an official primary page that we opened and read on
   2026-11-14 rather than trusting search snippets: the NobelPrize.org press
   release (q01), the Booker Prize Foundation press release (q02), Apple's Form
   8-K Exhibit 99.1 on SEC EDGAR and its Newsroom release (q03), NASA's
   splashdown image caption (q04), python.org's 3.15.0 release page (q05), two
   Federal Reserve Board press releases (q06, q10), FIFA's release on the final
   (q07), the IMU's Fields Medals 2026 page (q08), and ACM's Turing Award page
   (q09). Secondary sites were less reliable: one listed a different 2026
   Turing laureate, and news reports gave several different maximum distances
   for Artemis II, so we dropped a distance question and asked for the
   splashdown date instead. The Booker press release is timestamped 2 November
   2026 while news reports date the ceremony 9 November, so q02 asks only for
   the author and novel. The keys quote primary wording where it helps, because
   the judge cannot open URLs. The grader check confirmed that the keys and
   rules work: the oracle scored 1 on all ten tasks, the wrong-answer agent
   scored 0 on all ten, and no trial errored. `eval/oracle/` keeps q01's pair.

3. Reliability: what do pass@1 and pass^5 say about your system?

   The final job ran each of the ten questions five times: 50 trials, 0
   errors, 0 retries. All 50 passed, so pass@1 = 50/50 = 1.0 and pass^5 =
   10/10 = 1.0. Harbor's mean reward (1.0) agrees with pass@1. No question
   failed, so there is no failure to explain from the answers. According to
   the judge's reasons, every answer gave the key and none gave the wrong
   answer its pass rule excludes. For example, the q04 answers give April 10
   and mention April 11 only as the UTC date, and the q08 answers that mention
   Joshua Zahl call him a collaborator, not the medalist.

   pass@1 says that a single run of our system usually gets these questions
   right. pass^5 is the stricter measure: it asks whether the system is right
   every time, and on this set it was. On these ten questions the system is
   reliable as well as accurate. The planner → six researchers → writer
   pipeline found the primary source on every run, even for questions with a
   tempting wrong answer.

   The numbers have limits. Ten questions and 50 trials is a small sample.
   With 0 failures in 50 trials, the rule of three puts the 95% upper bound on
   the per-trial failure rate at about 3/50 = 6%. Each question is a
   single-fact lookup on a settled event with an official page, so this set
   tests retrieval and disambiguation, not long multi-hop synthesis. A perfect
   pass^5 here does not mean the system would stay consistent on harder
   questions. The judge's diagnostic scores show where the variation is
   instead. Factual accuracy and completeness stay at 0.9–1.0, but citation
   accuracy averages 0.68 for q04 and 0.74 for q01 and q07. The judge says it
   cannot verify citations without a trace or source excerpts, and that many
   answers cite URLs other than our reference source. Tool efficiency is
   unscored (0.5) in every trial because we send no trace. The answers also
   vary a lot in length, from 88 bytes (q08: "Hong Wang" plus the IMU URL) to
   6.5 KB (q09). That does not change pass or fail, but it does change how much
   a reader can check.

4. Judge: how well did the judge's verdicts match yours, and why?

   We labeled 12 trials by hand (`eval/hand-labels.jsonl`): at least one from
   every question, plus a second trial each for q03 and q04, whose pass rules
   are the trickiest (a revenue range, and US-local vs UTC dates). One team
   member read each trial's full `answer.md` with the question, key and pass
   rule, and labeled it pass or fail without the judge's verdict alongside.
   All 12 were labeled pass. The judge also passed all 12, so agreement is
   12/12 = 1.0, with no disagreements to explain.

   The verdicts match because our pass rules give the judge little room to
   interpret. Each one checks a single name, number or date. Each names the
   wrong answers it fails and the variants it accepts, so the judge and a
   person make the same check. The borderline-looking answers show this. q08's
   answer is only "Hong Wang" and one URL, and q04's answers mention April 11.
   The judge's reasons apply the rule the same way we did: the short answer
   still names the key, and April 11 appears only as the UTC date.

   This agreement rate has limits. Every trial passed, so the 12 labels test
   the judge only on correct answers: it did not pass a wrong one or fail a
   right one. They do not show how the judge treats near-misses. That evidence
   comes from the grader check, where the judge gave 0 to all ten
   wrong-answer trials and 1 to all ten oracle trials (`eval/oracle/`). The
   labeler also knew from the run summary that every trial had passed. We
   labeled against the key and pass rule, but the labels were not fully blind.
   Finally, we agree with the judge only on pass/fail. Its diagnostic scores
   are another matter. It rates citation accuracy around 0.6–0.9 because it
   cannot open URLs or see source excerpts without a trace. We did not
   re-verify every cited URL either, so those scores remain unchecked
   diagnostics, not hand-verified judgments.
