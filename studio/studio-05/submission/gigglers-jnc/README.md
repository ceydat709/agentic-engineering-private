# venues: an MCP server for Manhattan wedding venues

A stdio MCP server over a local SQLite database of 15 **fictional** wedding venues
(invented names, prices and capacities, set in real Manhattan neighborhoods).
Written in Python with the official MCP SDK 2.x (`MCPServer`).

## Tools

| Tool | What it does | readOnly | destructive | idempotent | openWorld |
|---|---|---|---|---|---|
| `search_venues` | Filter by neighborhood, type, min capacity, max price per guest, setting | yes | no | yes | no |
| `get_venue` | One venue by id | yes | no | yes | no |
| `count_venues` | Total number of venues | yes | no | yes | no |
| `add_venue` | Insert one venue | no | no | no | no |
| `delete_venue` | Delete exactly one venue by id; bulk deletes are refused in code | no | yes | yes | no |

## Run it

From this folder:

```bash
uv sync                 # install the mcp SDK into .venv
uv run seed.py          # create or reset venues.db (15 rows)
uv run server.py        # start the server on stdio (Codex and the Inspector start it for you)
```

`DB_PATH` picks a different database file (default `venues.db` next to `server.py`),
so each teammate or eval run can use its own copy. The server seeds the file if it
does not exist. Neither the Inspector nor Codex passes your shell's environment to
the server, so set it explicitly:

```bash
# Inspector: run from this folder; -e goes after the server command
npx -y @modelcontextprotocol/inspector@2.10.1 --cli uv run server.py -e DB_PATH=/tmp/venues-b.db \
  --method tools/call --tool-name count_venues --format json -q
```

The Inspector CLI parses flags anywhere on the line, so it swallows server flags
like `uv run --directory ...`. Always run it from this folder with plain `uv run server.py`.

## Register with Codex

```bash
codex mcp add venues -- uv run --directory "$(pwd)" server.py
# with a separate database:
codex mcp add venues --env DB_PATH=/tmp/venues-b.db -- uv run --directory "$(pwd)" server.py
```

`--directory` lets Codex start the server from any working directory.

## Where "delete all" is refused

`delete_venue` in `server.py` accepts one positive integer id (an int or a digit
string). Anything else (`"all"`, `"*"`, `"1,2,3"`, `"1 OR 1=1"`, `0`, `-1`)
reaches the explicit check and raises `ToolError` (exit code 5 in the Inspector).
Lists, booleans and floats are rejected earlier by the strict input types. The
delete runs `DELETE ... WHERE id = ?` and rolls back unless exactly one row changed.
