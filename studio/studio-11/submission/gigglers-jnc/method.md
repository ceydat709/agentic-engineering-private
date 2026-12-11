# Method

## Project, tools and tasks

- **Project:** Rumor Mill, our final project. It lives in this repository, in `final-project/rumor-mill/`.
- **Tool:** Claude Code (desktop app, Code tab), model Claude Opus 5.5. Each session writes one JSONL log, with a timestamp on every message and tool call.
- **Logs:** the build ran in two sessions. The second continues the first after a context compaction.
  - `traces/s1.jsonl.gz`: session `b5f7413b`, Nov 29 01:49 to 08:53 UTC.
  - `traces/s2.jsonl.gz`: session `d932c131`, Nov 29 19:07 to Nov 30 14:15 UTC.
  - `traces/s2-sub1.jsonl.gz`: a subagent (web fetch) that s2 started during t18.
  - A third file, `8d3686c0`, is a "side chat" fork. Its first 1,517 lines are identical to s2, and the 14 lines after them add no work. We left it out.
- **Tasks:** one task per commit the agent made for Rumor Mill. That gives 25 tasks, t01 to t25, in time order.
  - **Folded in:** `b606d71` belongs to t20, since it is the 10-second "mark done" commit right after `aa1ad89`.
  - **Left out:** commits outside these sessions (the PR #11 merge `d0c87b4`, `08d8663` and the two teammate commits). Their work has no agent log here.

The tasks were not written for this studio. They are the real build, which is why they share two long logs instead of having one log each.

## Task spans

Each task is a line range in one log, listed in `task_spans.csv` (`start_line`, `end_line`). Line numbers count from 1 in the uncompressed log; cleaning did not add or remove lines.

- **Start:** the human prompt that asked for the task. Questions the human asked just before it, with no commit of their own, are included. Examples: "is there anything more we can do" opens t10, and "what work still needs to be done" opens t25.
- **Several commits in one turn:** when one prompt produced several commits (t04 to t06, t10 to t13), the next task starts on the line after the previous task's commit result or claim.
- **End:** the task's last line about its own work. That is the claim message, or the commit result if the commit follows the claim.
- **Q&A left out:** turns with no commit that the next task does not build on are in no task. Examples: the budget questions, s1:892 to s1:1021, and the "where's the resume book" aside at s1:2394.

## Rule for the three times

`times.py` applies this rule to the traces and writes `tasks.csv`; anyone can re-run it (`python3 times.py > tasks.csv`). Times are in minutes.

1. **Records used:** inside a task's span, take the `user` and `assistant` records that have a `timestamp`. Skip compaction summaries (`isCompactSummary: true`), whose timestamps belong to the compaction, not to the work.
2. **Human records:** a human prompt is a `user` record with `origin.kind == "human"`. An answer to the agent's `AskUserQuestion` (a `tool_result` whose `tool_use_id` is an AskUserQuestion call) is also human time. Task notifications (`origin.kind == "task-notification"`) are not human: they mark a background job finishing, so the time before them is the agent's.
3. **Walking the span:** walk the records in line order and give each gap between two neighbouring records to one bucket. A negative gap counts as 0.
   - **review_min:** the gap ends on a human prompt or a human answer. This is the person reading the output and deciding what to do. One gap counts at most **15 minutes**; anything longer is time away (overnight, other work).
   - **fix_min:** the gap ends on an agent record (a model message or a tool result), and either:
     - the current turn was opened by a **fix prompt**: a prompt that reports or asks about a defect in the agent's earlier output (`fix_turns` in `task_spans.csv`); or
     - the line falls in a **fix range**: lines where the agent finds and repairs a defect from an earlier task's commit, from the first line that shows the defect to the line where its fix passes the tests (`fix_ranges` in `task_spans.csv`).
   - **ai_min:** every other gap that ends on an agent record. This is the agent working, including waiting on its own tools and background jobs.
4. **After the task:** if the next `user` or `assistant` record with a timestamp after the span's last line (skipping compaction summaries, as in step 1) is a human prompt, the gap up to it is added to `review_min` (capped at 15). That is the person reading the final answer. A task that ends mid-turn, with the agent going straight on to the next task, gets none.
5. **What fix does not include:** the agent fixing its own fresh mistake before it commits (a failing test it then repairs) is part of building the task, so it stays in `ai_min`. Fix time is time spent correcting something already committed, or something the human pointed out.
6. **tokens:** summed over the task's assistant messages, each counted once by `message.id`: `input_tokens + output_tokens + cache_creation_input_tokens + cache_read_input_tokens`. Cache reads are most of it. t18 also counts its subagent log.
7. **started_at / ended_at:** the first and the latest timestamp in the span.

### Fix prompts and fix ranges

| task | where | why it is fix time |
|---|---|---|
| t02 | s1:168 (prompt) | "why is there a new pr": the agent had made a branch nobody asked for (t01) |
| t07 | s1:1064–1080 | the offline strict-schema check rejects two schemas from t06's client; rewritten and tested |
| t12 | s1:1950–1959 | the type check fails on t11's `tsconfig`; fixed |
| t15 | s1:2206 (prompt) | the question about requesting access leads the agent to retract its "gated" claim from t10/t13/t14 |
| t15 | s1:2343–2353 | t10's adapter crashes on the real JSONL; `splitlines()` replaced |
| t16 | s2:110, s2:137 (prompts) | a teammate's report of the FEVER score bug in t09's `locate`, then "i think you should fix it" |
| t18 | s2:470–601 | real B0 runs fail (t05/t07 defects); diagnosed, fixed, tests pass, B0 rerun completes |
| t23 | s2:1116–1189 | Wikipedia returns 403 to t08's User-Agent; fixed and tested |
| t25 | s2:1469 (prompt) | "stop asking about the due date" |

## Test for verified success

A task is a verified success (`verified_success = yes`) when all three hold:

1. Its commit is on `main` (`records/git-log.txt`).
2. The last check the agent ran in the span before claiming (tests, type check, a real run) passed. Tasks that only change documents have no check, and this condition does not apply to them.
3. No later record shows its change was wrong. That means no later commit fixes a defect introduced by its commit (`records/commits.txt` and the trace lines where the defect shows), and the human did not correct its output in a fix prompt.

A task that fails any one is `no`. It is then a failed or fixed task in `failures.md`. `claims.csv` cites the line or commit behind each `no`.

Fix time is booked to the task in which the repair happens, which is not always the task that caused the defect. A task with `fix_min > 0` whose own result passed is listed in the second part of `failures.md`, with the failed task it repairs.

`claimed_success` is `yes` when the claim message says the task is done or its checks pass, and `no` otherwise. That includes a message that only says what the agent will do next.
