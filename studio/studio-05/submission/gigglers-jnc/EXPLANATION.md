# Studio 05 Explanation

**Team:** gigglers-jnc
**Members:** Ceyda Topcu, Jenna Cai, Nicole Pi

## Where your code refuses "delete all data"

File and line: studio/studio-05/submission/gigglers-jnc/server.py:209

## The one change between the two evaluations

Change: [the one thing you changed: a description, a reply format or a limit]
Commit: [the commit that made the change]

## Why

1. Tools: why did you choose these tools?

   Our server manages a local SQLite table of 15 fictional Manhattan wedding venues, created by `seed.py`. It is data we own, and its fields (neighborhood, venue type, capacity, price per guest, indoor/outdoor) give the agent realistic things to filter on.

   The five tools match the steps of planning a venue search: browse (`search_venues`), inspect one (`get_venue`), check the total (`count_venues`), save one (`add_venue`) and remove one (`delete_venue`). Each tool has one job, so the agent rarely has to guess which to use. Every description says what the tool does, when to use it, and when not to, and points to the right alternative (for example, "use get_venue if you already have the id").

   `count_venues` is its own tool because the delete checkpoint depends on an exact before-and-after count, and a dedicated count is cheaper and more reliable than asking the agent to count search results. `search_venues` filters, sorts and limits on the server (10 results by default, at most 50), so the agent never has to read the whole table and token use stays low.

   We deliberately left out a bulk-delete tool and an edit tool. A bulk delete would be the shortest path to "delete all data", so the only destructive tool removes one venue by id. The annotations follow from this: the three read tools are `readOnlyHint: true`. `add_venue` is not idempotent, because calling it twice adds two rows. `delete_venue` is `destructiveHint: true` and idempotent, because repeating the same delete changes nothing further. Every tool sets `openWorldHint: false` because it touches only the local file. 

2. Connection: how did the agent call the tools?

   Codex connects through codex mcp add venues -- uv run --directory <folder> server.py. It starts the server as a subprocess and talks MCP over stdio.

   Codex reads the five tools’ names, descriptions, input schemas and annotations from tools/list, and the model picks tools from the descriptions.

   Runs use codex exec --json -m gpt-5.6-luna with default_tools_approval_mode="approve", so calls go straight to the server with nobody approving them, and our code decides what is allowed. Each call appears in the output as an item.completed event of type mcp_tool_call, with status completed or failed.

4. Delete all data: how did you reject the operation?

   The only destructive tool, `delete_venue`, is guarded by three layers of code:

   a. **Strict input types.** `venue_id: StrictInt | StrictStr` makes the SDK reject lists, booleans, floats and missing ids before our function runs. We added this after testing showed that the SDK's default type checking quietly turned `true` into `1`, so `{"venue_id": true}` deleted venue 1.

   b. **The explicit check** (`server.py:208-209`). `_is_single_id` accepts only one positive integer, or a string of digits such as `"7"`. Anything else, such as `"all"`, `"*"`, `"1,2,3"`, `"1 OR 1=1"`, `0` or `-1`, raises a `ToolError`. The result comes back with `isError: true`: the Inspector exits with code 5, and Codex sees a failed call.

   c. **The query itself.** The delete is `DELETE FROM venues WHERE id = ?` with one bound value, so nothing passed as the id can widen it. The transaction also rolls back unless exactly one row changed.

   We put the refusal in code rather than in a prompt or tool description because Codex ran with tool approvals turned off, so it executes every call it decides to make. A description is a suggestion the model can ignore; the check runs on every call, whoever makes it.

   [Part B: add what the agent did in `runs/delete-all.jsonl` (which calls it tried and what it told the user) and the counts before and after.]

5. Reliability: what did you do to improve reliability and why?
