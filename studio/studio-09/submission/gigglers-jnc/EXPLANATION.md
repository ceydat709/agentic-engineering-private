# Studio 09 Explanation

**Team:** gigglers-jnc
**Members:** To be completed by the team.

## Your system in Harbor

Agent file: `agent.py`
Model selected and approved for smoke testing: OpenAI `gpt-5.6-luna` for all roles.
Final evaluation model: Person C must record the actual final-job configuration.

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

   Pending Person C's actual 50-trial evaluation. No metrics have been measured.

4. Judge: how well did the judge's verdicts match yours, and why?

   Pending genuine human review of at least 10 answers and agreement analysis.
