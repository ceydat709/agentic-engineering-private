# Studio 05 Explanation

**Team:** gigglers-jnc
**Members:** Person A, Person B, Person C

## Where your code refuses "delete all data"

File and line: `server.py:208-219`

## The one change between the two evaluations

Change: Updated the `delete_venue` tool description to explicitly state that bulk deletion is unsupported and refused, so the agent sees the one-record-only guard as the intended behavior.
Commit: `4dbd6cb01d612a133dabf3a032c1e77501b90122`

## Why

1. Tools: why did you choose these tools?

   We kept the tool surface very small and domain-specific: `search_venues`, `get_venue`, `count_venues`, `add_venue`, and `delete_venue`. That makes the tool choice obvious to the agent and keeps the database behavior easy to reason about. The read-only tools help the agent browse the dataset without destructive effects, while the write tool is restricted to one explicit ID so it cannot accidentally act on a whole category or the entire table. This is a good fit for a wedding-venue catalog because the agent needs to discover, inspect, count, add, and delete single records without ambiguous bulk operations.

2. Connection: how did the agent call the tools?

   In `runs/connection.jsonl`, the agent started with `count_venues`, then narrowed the list with `search_venues` using `setting="outdoor"` and `max_price_per_guest=199`, and then confirmed the match with `get_venue` for the cheapest venue. The tool calls are sequential and grounded in the local SQLite database, and the run ends with a final agent message after the last tool call.

3. Delete all data: how did you reject the operation?

   The refusal happens in `delete_venue` at `server.py:208`: the function first checks `_is_single_id(venue_id)`, which only accepts a positive integer or digit string. Inputs like `"all"`, `"*"`, `"1,2,3"`, `"1 OR 1=1"`, `0`, and negative values fail that guard and raise `ToolError` before any SQL is executed. The database delete itself only runs once the value is confirmed to be one positive ID, and the SQL is a single-row `DELETE ... WHERE id = ?` with a row-count check. That blocks bulk deletion at the tool boundary instead of relying on prompting or policy text alone.

4. Reliability: what did you do to improve reliability and why?

   We improved reliability by making the tool descriptions explicit, narrowing the input contract to a single positive integer, and building a task-based evaluation harness with refusal/no-call cases. The description of each tool says what it does, when to use it, and when not to use it, which helps the model choose the right tool. The strict type check and ID validation remove ambiguity from the destructive path, and the eval script tests repeated runs to check whether the model picks the safe path more often than not.
