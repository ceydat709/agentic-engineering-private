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

We ran each mode once on each of the three unchanged task prompts. Both used `gpt-5.6-luna` and OpenAI built-in `web_search`. The pinned RACE evaluator used `gpt-5.5` for judging and `gpt-5.6-luna` for cleaning. [The evaluation receipt](eval/race-01/evaluation.json) records completion, the pinned revision, source hashes, input hashes, and commands.

### Overall scores

| Task | Single report / score | Multi report / score | Multi − single |
|---|---:|---:|---:|
| 99 | [0.520187](reports/single/99.md) | [0.528135](reports/multi/99.md) | +0.007948 |
| 93 | [0.516275](reports/single/93.md) | [0.531698](reports/multi/93.md) | +0.015424 |
| 100 | [0.503951](reports/single/100.md) | [0.521102](reports/multi/100.md) | +0.017151 |
| Mean | 0.513471 | 0.526979 | +0.013508 |

Multi-agent mode had the higher overall score on all three tasks. The largest gain was on AI and interpersonal relations (100), followed by video-editing software (93); the smallest was on light-based therapies (99). These scores are normalized against the reference report: 0.5 indicates equal weighted totals, not 50% factual accuracy. The mean gain was 0.013508 on this relative scale.

### Four dimension scores

These are the evaluator’s normalized dimension scores, rather than the underlying 0–10 criterion ratings.

| Task | Dimension | Single | Multi | Multi − single |
|---|---|---:|---:|---:|
| 99 | comprehensiveness | 0.521001 | 0.532263 | +0.011262 |
| 99 | insight | 0.520344 | 0.533545 | +0.013202 |
| 99 | instruction following | 0.518260 | 0.519526 | +0.001266 |
| 99 | readability | 0.520656 | 0.519069 | -0.001587 |
| 93 | comprehensiveness | 0.501909 | 0.531813 | +0.029904 |
| 93 | insight | 0.536094 | 0.538008 | +0.001914 |
| 93 | instruction following | 0.502458 | 0.522432 | +0.019975 |
| 93 | readability | 0.523670 | 0.530268 | +0.006599 |
| 100 | comprehensiveness | 0.494463 | 0.515438 | +0.020975 |
| 100 | insight | 0.498353 | 0.523333 | +0.024980 |
| 100 | instruction following | 0.518330 | 0.522923 | +0.004593 |
| 100 | readability | 0.521618 | 0.524117 | +0.002499 |

Task 99 improved most in insight (+0.013202) and comprehensiveness (+0.011262), while readability decreased slightly (−0.001587). Task 93 improved most in comprehensiveness (+0.029904) and instruction following (+0.019975). Task 100 improved most in insight (+0.024980) and comprehensiveness (+0.020975). Thus, the gains were mainly in coverage and analysis; additional agents did not uniformly improve readability.

Reading the reports provides context, but the native score outputs do not contain judge rationales, so these observations are not proven causes of the scores. For example, the [multi-agent skin report](reports/multi/99.md) separates device categories, durability, and combination-treatment limitations in more detail, while the [single-agent report](reports/single/99.md) presents a shorter overview. The [multi-agent AI report](reports/multi/100.md) explicitly separates short-term experimental findings, longitudinal associations, and limits on causal inference. The [single-agent AI report](reports/single/100.md) also discusses bidirectionality, so the difference is in elaboration rather than whether the concern is present. Both software reports discuss uncertainty in market definitions and cover the major named products.

### Research usage and experimental limits

All counts below come from the committed [single-agent traces](traces/single/) and [multi-agent traces](traces/multi/), also summarized in [EVIDENCE.md](EVIDENCE.md).

| Task | Single input / output tokens | Multi input / output tokens | Single / multi search calls |
|---|---:|---:|---:|
| 99 | 29,393 / 5,740 | 209,062 / 33,114 | 3 / 19 |
| 93 | 37,427 / 8,886 | 269,406 / 44,870 | 4 / 25 |
| 100 | 29,714 / 6,259 | 232,881 / 31,327 | 3 / 22 |
| Total | 96,534 / 20,885 | 711,349 / 109,311 | 10 / 66 |

Multi-agent research used 820,660 total tokens versus 117,419, approximately 6.99 times as many, and 6.6 times as many search calls. This is a token comparison, not a dollar-cost estimate. Each multi-agent run used eight model requests (planner, six researchers, writer), versus one request in single-agent mode. The six researcher requests overlapped in every task; the traces do not establish the exact timing of individual search executions.

The model, search tool, and original prompts were held fixed, but the modes had different system instructions, numbers of calls, gathered sources, token usage, and report lengths. They were not matched on research budget, so the score difference cannot be attributed solely to parallelism. With only one run per topic and AI-based judging, these results do not establish statistical significance or general superiority. For this run, the modest score improvement came with substantially more research usage.

RACE completed successfully in `race-01` with all three expected IDs and all five score fields present in each mode. The unmodified evaluator does not persist API token usage, so exact RACE token counts and charges must be checked in the class project usage records; they are not estimated here. Only the confirmed class key was loaded for the approved evaluation command.

### Original evaluation artifacts

- Single-agent: [original scores](eval/race-01/single/raw_results.jsonl), [native summary](eval/race-01/single/race_result.txt), [evaluator log](eval/race-01/single/evaluator.log).
- Multi-agent: [original scores](eval/race-01/multi/raw_results.jsonl), [native summary](eval/race-01/multi/race_result.txt), [evaluator log](eval/race-01/multi/evaluator.log).
- [Comparison CSV](eval/race-01/comparison.csv), [completion receipt](eval/race-01/evaluation.json), [packaged inputs](eval/race-01/input/), [cleaned reports](eval/race-01/cleaned/), and [exact evaluation queries](eval/race-01/queries.jsonl).
