# Studio 06 Explanation

**Team:** gigglers-jnc
**Members:** Ceyda Topcu, Jenna Cai, Nicole Pi

## What did you build?

A deep research agent in Python on the OpenAI Responses API, with one shared core ([common.py](common.py), [run.py](run.py)) and two modes. Both modes use the same model (`gpt-5.6-luna`) and the same search tool (OpenAI's built-in `web_search`).

- **Multi-agent mode** ([multi_agent.py](multi_agent.py)): a planner splits the task into 6 sub-questions. Then 6 researcher sub-agents run concurrently via `asyncio.gather`, each making its own web searches and returning cited findings. Finally a writer combines all findings into one report with inline links and a reference list.
- **Single-agent mode** ([single_agent.py](single_agent.py)): one agent with `web_search` researches and writes the whole report itself, with no delegation.

`run.py --mode single|multi --task 99|93|100|all` writes each report to [reports/](reports/) and a compact trace to [traces/](traces/). The trace records every agent's start and end time, token usage and number of searches. In the multi-agent traces ([traces/multi/](traces/multi/)), all six researchers start before any of them finishes. [EVIDENCE.md](EVIDENCE.md) turns those traces into a timeline of the parallel run.

Multi-agent run summary (seconds since the run started, from the traces):

| Task | Researchers started | Last researcher start | First researcher end | Last researcher end | Searches per researcher | Total searches | Run time |
|---|---|---|---|---|---|---|---|
| [99](traces/multi/99.json) | 6 | 5.6 | 37.3 | 59.9 | 2, 4, 3, 2, 4, 4 | 19 | 135 |
| [93](traces/multi/93.json) | 6 | 5.4 | 55.1 | 89.7 | 4, 3, 5, 3, 5, 5 | 25 | 180 |
| [100](traces/multi/100.json) | 6 | 4.3 | 42.7 | 69.5 | 3, 3, 3, 4, 4, 5 | 22 | 137 |

All six researchers were searching at the same time in every task, and none failed.

## Why did you choose these agent roles and this architecture?

**Planner -> 6 parallel researchers -> writer.** A single agent researching a broad prompt tends to go deep on the first few angles it finds and run out of attention for the rest. We split the work so that each role does one thing:

- **Planner** (no tools, structured JSON output). Deciding *what* to research is a reasoning step, not a search step, so it has no tools. A strict JSON schema forces exactly 6 sub-questions, which [multi_agent.py](multi_agent.py) can parse reliably. Its prompt asks for non-overlapping sub-questions that together cover background, current state and key players, recent evidence, comparisons, risks, and outlook. This is the coverage RACE's comprehensiveness dimension rewards.
- **6 researchers** (each its own Responses API call with `web_search`). Each researcher gets the overall task plus one sub-question, so its searches stay focused while it still knows the context. They run concurrently with `asyncio.gather`, so the research phase takes about as long as the slowest researcher instead of the sum of all six (37–90 s in our traces). Six is above the studio's minimum of five and matches the six coverage areas the planner targets. Each researcher returns bullet-point facts with source URLs rather than prose, so the writer gets dense, citable material. A failed researcher is logged and skipped, so one failure doesn't end the run.
- **Writer** (no tools). Synthesis is separate from searching, so the writer sees all six sets of findings at once and can compare across them, build tables, and cite the URLs the researchers collected. It has no search tool, which keeps it grounded in the gathered evidence rather than starting new research.

All agents share one helper, `respond()` in [common.py](common.py), so every call is logged the same way (start/end times, tokens, searches). That is what makes the parallel timeline in the traces trustworthy.

**Single-agent baseline.** [single_agent.py](single_agent.py) uses the **same model (`gpt-5.6-luna`), the same `web_search` tool, the same `respond()` helper, and the unchanged task prompt**. Its instructions ask for the same coverage areas and the same report format as the planner and writer prompts. The only difference is the architecture: one agent plans, searches, and writes within a single call, with no delegation. Holding the model, tool, and output format fixed means that any RACE difference between the modes comes from decomposition and parallel research, not from a stronger model or a better search engine.

## How did the single-agent and multi-agent results compare?

Pending Ceyda's single-agent reports and the human-approved RACE evaluation.
No scores have been generated or assumed in this branch.

The available multi-agent reports are [99](reports/multi/99.md),
[93](reports/multi/93.md), and [100](reports/multi/100.md).
[Generated evidence](EVIDENCE.md) validates six overlapping researcher requests
with successful web-search calls for each task and records their token usage.
Both modes are intended to use `gpt-5.6-luna` and built-in `web_search`; actual
single-agent usage and any differences must be checked once those traces arrive.

After evaluation, compare each task's overall score and all four dimensions
(comprehensiveness, insight, instruction following, readability), link the three
single-agent reports, both original `raw_results.jsonl` and `race_result.txt`
files, and `comparison.csv`. Report token usage from both modes' traces. RACE's
overall score is relative to its reference, with 0.5 indicating equal weighted
totals; it is not a percentage of correct answers.
