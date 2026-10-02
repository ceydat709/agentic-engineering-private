# Studio 03 Explanation

**Team:** Team 8/Gigglers JNC
**Members:** Ceyda Topcu, Jenna Cai, Nicole Pi

## Patterns tried

We tried two patterns, specifically direct ReAct and plan-first and in total, we did three saved runs. Two runs were ReAct and one was plan-first. Throughout this, we used the same question, tool, model, and 8-call budget. In ReAct the model chose every next step as it went and the plan-first, added one fixed planning step before the same loop. Our first ReAct run (`20261001T232401-f5305dd7`) went over the word limit at 413 words and stopped, so we added a separate final-report call and ran ReAct again. In that second ReAct run (`20261001T233952-c7b53cdd`), the model searched for Codex twice and OpenClaw once, then extracted the OpenClaw docs (`call_JoqHChAKGxVTi8ABB6lnPlzo`). It stopped asking for tools at research call 5, with two calls still unused. It never opened Codex source, so its Codex claims came from GitHub issues and blog snippets (`call_eh8NTenNIbmuCAv6bpAnt5UZ`). 

The plan-first run (`20261001T234308-7546c92a`) wrote a numbered plan with tools off, then ran the same loop with the plan as guidance. It skipped the "reproduce behavior" step since Tavily can't run either program, but it used all six research calls. The last one extacted `compact_remote_v2.rs` (`call_TO4ApFgogOg6qVtv9brAa3iL`), which gave it real Codex code to cite. On OpenClaw, both runs used the same docs page and came out about the same. Compared with the second ReAct run, the extra coverage cost 8 model calls vs. 6, about twice the input tokens (42,836 vs. 20,125) and 36.4 s vs. 23.7 s. With only one completed run of each pattern, we can't say either one is better in general. 

## Runs and comparison

| Metric | Direct / ReAct | Plan-and-Execute |
|---|---|---|
| Run ID | `20261001T233952-c7b53cdd` | `20261001T234308-7546c92a` |
| Plan origin (none, model-generated, or human) | none | model-generated (tools disabled, call 1) |
| Model calls | 6 (5 research + 1 final synthesis) | 8 (1 planning + 6 research + 1 final synthesis) |
| Bash tool calls | 4 | 5 |
| CLI executions | 4 (all exit 0) | 5 (all exit 0) |
| Rejected tool calls | 0 | 0 |
| Input / output / cached tokens | 20,125 / 1,417 / 7,128 | 42,836 / 2,385 / 17,305 |
| Wall time | 23.7 s | 36.4 s |

Both runs used the same settings (`gpt-5.6-luna`, reasoning effort `none`, `store=False`, one tool call at a time, 2,400-token output cap, 8-call budget) and both finished cleanly with `escalation_required: false`. Sources were all accessed 2026-10-01. Numbers are straight from each run's `summary.json`, and all the token counts came back (`complete: true`), so nothing's unknown.

For OpenClaw, the two runs ended up pretty much the same. They both pulled the official docs page `https://docs.openclaw.ai/concepts/compaction` (ReAct `call_JoqHChAKGxVTi8ABB6lnPlzo`, Plan `call_BU2d7XVqTNhbds7KcW0eG8cM`), and since our tool cuts output at 12,000 characters they only saw the top of it. That was still enough to back up the main stuff in both reports: it auto-compacts near the context limit and after an overflow error (then retries), `/compact` forces it and can take focus text, `keepRecentTokens` defaults to 20,000, tool calls stay paired with their `toolResult`, images become omission markers, and the full history stays on disk while compaction only changes what the model sees. The Plan run also grabbed `maxActiveTranscriptBytes` and `/new` from a search result for the docs page (`call_v2KYGTTHzSa8YKTABEMmqIyG`), and the ReAct run mentioned the reminder to save notes to memory files before compacting. Neither found an OpenClaw version or a docs date, which both reports admit.

Codex is where things actually split, and the Plan run did better here. The ReAct run never opened any Codex source code. Its Codex claims came from search snippets: two GitHub issues (#48616 and #16033, `call_eh8NTenNIbmuCAv6bpAnt5UZ`) for `model_auto_compact_token_limit` and a case where auto-compaction broke in headless `exec` mode, plus some third-party blogs and a gist (`call_NjZqyYVxtVBaY4P5KrXA1bj8`: badlogic's gist, justin3go.com, kangwooklee.com) for the `templates/compact/` / "handoff summary" stuff. The annoying part is that the report credits that last bit to "Codex source" and links `openai/codex/tree/main/codex-rs/core`, a page the run never opened, so the citation points somewhere it didn't actually get the info from. The Plan run, on the other hand, actually extracted `codex-rs/core/src/compact_remote_v2.rs` on `main` (`call_TO4ApFgogOg6qVtv9brAa3iL`), and when we checked, the extract really does have the `CompactionTrigger::Auto`/`Manual` split, `RETAINED_MESSAGE_TOKEN_BUDGET = 64_000`, and `MAX_RETAINED_AGENT_MESSAGE_TOKENS = 10_000`. It was careful to call those retention budgets instead of claiming they're the trigger. The bit about the auto-compact limit getting clamped to the context window is from commit `40de788`, but it only saw that in a search snippet (`call_S6MVKmGPaNnswQK0jErIemAh`), not the full commit. On Codex's summary contents, what gets dropped, and session persistence, the Plan report just says "unsupported," and the ReAct one lands in about the same place with shakier evidence. Neither run looked at OpenAI's actual Codex docs, which is kind of an obvious miss. Versions were a problem across the board too: both used whatever was on `main` with no pinned commit or release, and neither found an OpenClaw version.

The ReAct run stopped searching after four tool calls and answered at research call 5, so it left two of its seven research calls on the table. The Plan run used all six of its research calls. It mostly stuck to plan steps 2 and 3 (go get primary sources for each tool), tried step 1 (versions) without much luck, and skipped step 4 ("reproduce behavior where possible") since it can only search and extract with Tavily and can't run either program. The eight-row comparison table from step 5 also got squished to five rows to fit under 400 words.

Planning did cost more. The Plan run made 2 more model calls (planning + one more research call) and 1 more CLI execution. It used about 2.1x the input tokens (42,836 vs 20,125), mostly because every later request dragged along a longer history with the plan and two 12,000-character extracts in it, and about 1.7x the output tokens, a lot of which is just the 637-token plan. Cached input was higher too (17,305 vs 7,128), and it took 12.6 seconds longer, about 7 of which was just the planning call (23:43:08 to 23:43:15 in the trace). What we got for that was one real Codex source file the ReAct run never looked at, which was the biggest factual difference between the two reports. But it's one pair of runs on one question, so we can't really say one pattern is better in general.

We also kept an earlier ReAct run, `20261001T232401-f5305dd7`, which got stopped (`stop_reason: report_word_limit`, `escalation_required: true`) because its answer at research call 5 went over 400 words. It made 5 model calls, 4 Bash tool calls, 4 CLI executions, and 0 rejected calls, used 18,678 / 814 / 8,987 input/output/cached tokens, and took 16.4 s. Funnily enough it's the only run that opened `codex-rs/core/src/compact.rs` (`call_XSxF7iV675rPDheyYRPJ1ZCr`), and that extract does back up what it said about `COMPACT_USER_MESSAGE_MAX_TOKENS = 20_000` and "live and persisted histories remain identical." But it also says the sources were "retrieved 21 February 2025," and that date isn't anywhere in what the tools returned, so the model just made it up. Good reminder that a report can sound well sourced and still have stuff in it nobody checked.

## Contributions

Write this section by hand. Do not use AI.


- **Nicole Pi:** [I reviewed Ceyda's first version of the loop, and then I added the functionality to allow $ in searches (with every argument re-quoted before Bash ran it), and I added source URLs, versions, dates, and access dates to the final-report prompt. Also wrote the runs and comparisons section]

- **Member: Jenna Cai jyc2179** [I mainly contributed to the implementation and debugging of the agent; executing Tavily searches through Bash tool and connecting tool outputs back into the model history. Also worked on setup of the ReAct and plan-first workflows, and running and validating the experiments.]

- **Member: Ceyda Topcu ct3131** [I wrote the initial version of `agent.py` specifically the first two TODOs in the template (response call and bash tool). I also added the plan-mode step. The shared loop I wrote is used by both of the modes. I also wrote the section explaining the two orchestration patterns we tried and comparing them using our three saved runs.]
