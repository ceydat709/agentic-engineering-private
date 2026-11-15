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

   Pending Person B's verified questions and explanation.

3. Reliability: what do pass@1 and pass^5 say about your system?

   Pending Person C's actual 50-trial evaluation. No metrics have been measured.

4. Judge: how well did the judge's verdicts match yours, and why?

   Pending genuine human review of at least 10 answers and agreement analysis.
