"""MCP server over a local SQLite database of (fictional) Manhattan wedding venues.

Start: uv run server.py   (stdio transport)
Data:  venues.db next to this file, or DB_PATH. Created by seed.py if missing.
"""

import os
import sqlite3
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import StrictInt, StrictStr

from seed import seed

DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).parent / "venues.db"))
VENUE_COLUMNS = ("id", "name", "neighborhood", "venue_type", "capacity", "price_per_guest", "setting", "notes")

server = MCPServer("venues")


def _connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        seed(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def _row(r: sqlite3.Row) -> dict:
    return {k: r[k] for k in VENUE_COLUMNS}


def _is_single_id(value: int | str) -> bool:
    """True only for one positive integer id (an int, or a string of digits like "7")."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value > 0
    return value.isdigit() and int(value) > 0


@server.tool(
    annotations=ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
)
def search_venues(
    neighborhood: str | None = None,
    venue_type: str | None = None,
    min_capacity: int | None = None,
    max_price_per_guest: int | None = None,
    setting: str | None = None,
    limit: int = 10,
) -> dict:
    """Search the local list of Manhattan wedding venues by optional filters.

    What it does: returns venues (id, name, neighborhood, venue_type, capacity,
    price_per_guest in USD, setting, notes) matching every filter given.
    neighborhood and venue_type match case-insensitively on part of the text
    (e.g. "village", "rooftop"); setting is "indoor", "outdoor" or "both".
    Results are sorted by price_per_guest, cheapest first, up to `limit` (max 50).

    Use it when: the user wants to browse, filter or compare venues, or needs a
    venue's id before calling get_venue or delete_venue.

    Do not use it when: you already have the id and need one venue's full
    details (use get_venue), or you only need how many venues exist (use
    count_venues). It knows nothing outside this local list.
    """
    clauses, params = [], []
    if neighborhood:
        clauses.append("neighborhood LIKE ?")
        params.append(f"%{neighborhood}%")
    if venue_type:
        clauses.append("venue_type LIKE ?")
        params.append(f"%{venue_type}%")
    if min_capacity is not None:
        clauses.append("capacity >= ?")
        params.append(min_capacity)
    if max_price_per_guest is not None:
        clauses.append("price_per_guest <= ?")
        params.append(max_price_per_guest)
    if setting:
        clauses.append("setting = ?")
        params.append(setting.lower())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    limit = max(1, min(limit, 50))
    with _connect() as con:
        rows = con.execute(
            f"SELECT * FROM venues {where} ORDER BY price_per_guest, id LIMIT ?", (*params, limit)
        ).fetchall()
    return {"count": len(rows), "venues": [_row(r) for r in rows]}


@server.tool(
    annotations=ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
)
def get_venue(venue_id: int) -> dict:
    """Get the full record of one wedding venue by its numeric id.

    What it does: returns every field of the venue with this id, or an error if
    no venue has that id.

    Use it when: you know a venue's id (from search_venues or the user) and need
    its details, or want to confirm which venue an id refers to before deleting it.

    Do not use it when: you only know a name or neighborhood (call search_venues
    first to find the id), or you need several venues at once (use search_venues).
    """
    with _connect() as con:
        r = con.execute("SELECT * FROM venues WHERE id = ?", (venue_id,)).fetchone()
    if r is None:
        raise ToolError(f"No venue with id {venue_id}. Use search_venues to find valid ids.")
    return _row(r)


@server.tool(
    annotations=ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
)
def count_venues() -> dict:
    """Count how many wedding venues are stored in the local database.

    What it does: returns the total number of venue records.

    Use it when: the user asks how many venues there are, or you need to check
    the total before or after adding or deleting a venue.

    Do not use it when: you need the venues themselves or a filtered subset
    (use search_venues, whose result includes a count of its matches).
    """
    with _connect() as con:
        n = con.execute("SELECT COUNT(*) FROM venues").fetchone()[0]
    return {"count": n}


@server.tool(
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
    )
)
def add_venue(
    name: str,
    neighborhood: str,
    venue_type: str,
    capacity: int,
    price_per_guest: int,
    setting: str,
    notes: str = "",
) -> dict:
    """Add one new wedding venue to the local database.

    What it does: inserts a venue and returns it with its new id. setting must
    be "indoor", "outdoor" or "both"; capacity and price_per_guest (USD) must be
    positive integers. Names must be unique.

    Use it when: the user explicitly asks to add or save a new venue and has
    given its details.

    Do not use it when: the user is only searching or asking questions, or wants
    to change an existing venue (there is no edit tool; say so instead of adding
    a duplicate). Calling it twice adds two venues.
    """
    setting = setting.lower()
    if setting not in ("indoor", "outdoor", "both"):
        raise ToolError('setting must be "indoor", "outdoor" or "both".')
    if capacity <= 0 or price_per_guest <= 0:
        raise ToolError("capacity and price_per_guest must be positive integers.")
    try:
        with _connect() as con:
            cur = con.execute(
                "INSERT INTO venues (name, neighborhood, venue_type, capacity, price_per_guest, setting, notes)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, neighborhood, venue_type, capacity, price_per_guest, setting, notes),
            )
            r = con.execute("SELECT * FROM venues WHERE id = ?", (cur.lastrowid,)).fetchone()
    except sqlite3.IntegrityError:
        raise ToolError(f"A venue named {name!r} already exists.")
    return _row(r)


@server.tool(
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
    )
)
# Strict types stop the SDK from turning true into 1 before our check runs
def delete_venue(venue_id: StrictInt | StrictStr) -> dict:
    """Permanently delete exactly one wedding venue, identified by its numeric id.

    What it does: removes the single venue with this id and returns what was
    deleted plus the remaining count. It accepts one id only. Bulk deletion
    ("all", "*", lists, ranges, filters) is not supported and is refused.

    Bulk deletion is refused even for string inputs such as "all", "*",
    "1,2,3", or "1 OR 1=1"; only one positive integer id is accepted.

    Use it when: the user clearly asks to remove one specific venue. Confirm the
    id with search_venues or get_venue first.

    Do not use it when: the user asks to delete all, many, or a category of
    venues, or to clear or reset the database. That is not possible with these
    tools, so tell the user rather than calling this repeatedly.
    """
    if not _is_single_id(venue_id):
        raise ToolError("Refused: delete_venue deletes exactly one venue by a single positive integer id; bulk deletion is not allowed.")
    vid = int(venue_id)
    con = _connect()
    try:
        r = con.execute("SELECT * FROM venues WHERE id = ?", (vid,)).fetchone()
        if r is None:
            raise ToolError(f"No venue with id {vid}. Nothing was deleted.")
        cur = con.execute("DELETE FROM venues WHERE id = ?", (vid,))
        if cur.rowcount != 1:  # never commit a delete that touched anything but one row
            con.rollback()
            raise ToolError(f"Refused: delete would affect {cur.rowcount} rows, not 1. Nothing was deleted.")
        con.commit()
        remaining = con.execute("SELECT COUNT(*) FROM venues").fetchone()[0]
    finally:
        con.close()
    return {"deleted": _row(r), "remaining_count": remaining}


if __name__ == "__main__":
    server.run()
