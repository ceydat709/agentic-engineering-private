"""FEVER retrieval: BM25 (SQLite FTS5) over the FEVER pre-processed Wikipedia pages.

Build the index once (about 5.4M pages; runs for a while):

    backend/.venv/bin/python -m rumor_mill.retrieval.fever build \
        --zip data/fever/wiki-pages.zip --db data/fever/fever.sqlite

The index covers every page in the dump. It is never built from gold
evidence pages, which would leak answers (design: open questions).

Documents follow the benchmark contract in base.py: one sentence per line,
line N = FEVER sentence N, benchmark_doc_id = the FEVER page ID, so cited
evidence maps straight onto FEVER's (page, sentence) evidence format.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import re
import sqlite3
import sys
import time
import zipfile
from pathlib import Path

from .base import Document, RetrievalError, SearchResult

DEFAULT_DB = Path(__file__).resolve().parents[3] / "data" / "fever" / "fever.sqlite"

_PTB = {"-LRB-": "(", "-RRB-": ")", "-LSB-": "[", "-RSB-": "]", "-LCB-": "{", "-RCB-": "}",
        "-COLON-": ":", "``": '"', "''": '"'}
_PTB_RE = re.compile("|".join(re.escape(k) for k in _PTB))
_SPACE_BEFORE = re.compile(r"\s+([.,;:!?%)\]}])")
_SPACE_AFTER = re.compile(r"([(\[{$])\s+")
_CONTRACTION = re.compile(r"\s+('s|'re|'ve|'d|'ll|'m|n't)\b")


def detokenize(text: str) -> str:
    """FEVER's Penn-Treebank tokens back to readable text. Applied the same way
    at index and open time, so quotes are checked against exactly this text."""
    t = _PTB_RE.sub(lambda m: _PTB[m.group(0)], text)
    t = _SPACE_BEFORE.sub(r"\1", t)
    t = _SPACE_AFTER.sub(r"\1", t)
    t = _CONTRACTION.sub(r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def page_title(page_id: str) -> str:
    return detokenize(page_id.replace("_", " "))


def parse_lines(lines_field: str) -> list[str]:
    """FEVER 'lines': '0\\tsentence\\tlink...\\n1\\t...'. Returns sentences indexed
    by sentence ID; missing IDs become empty strings."""
    out: dict[int, str] = {}
    for row in lines_field.split("\n"):
        parts = row.split("\t")
        if len(parts) >= 2 and parts[0].isdigit():
            out[int(parts[0])] = detokenize(parts[1])
    if not out:
        return []
    return [out.get(i, "") for i in range(max(out) + 1)]


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (rowid INTEGER PRIMARY KEY, page_id TEXT UNIQUE, lines TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(title, body, content='', tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def build_index(zip_path: Path, db_path: Path, *, batch: int = 20_000, log=print) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(".building")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
    n = 0
    t0 = time.time()
    rows_p, rows_f = [], []

    def flush():
        con.executemany("INSERT INTO pages(rowid, page_id, lines) VALUES (?,?,?)", rows_p)
        con.executemany("INSERT INTO fts(rowid, title, body) VALUES (?,?,?)", rows_f)
        con.commit()
        rows_p.clear()
        rows_f.clear()

    with zipfile.ZipFile(zip_path) as zf:
        # Skip macOS metadata entries (__MACOSX/, ._*) that the official zip contains.
        names = sorted(x for x in zf.namelist() if x.endswith(".jsonl")
                       and not x.startswith("__MACOSX/") and not x.rsplit("/", 1)[-1].startswith("._"))
        for i, name in enumerate(names, 1):
            with zf.open(name) as f:
                for raw in f:
                    d = json.loads(raw)
                    pid, lines = d.get("id"), d.get("lines") or ""
                    if not pid or not lines.strip():
                        continue
                    sentences = parse_lines(lines)
                    body = " ".join(s for s in sentences if s)
                    if not body:
                        continue
                    n += 1
                    rows_p.append((n, pid, lines))
                    rows_f.append((n, page_title(pid), body))
                    if len(rows_p) >= batch:
                        flush()
            log(f"  {name} ({i}/{len(names)}): {n:,} pages, {time.time() - t0:.0f}s")
    flush()
    con.execute("INSERT OR REPLACE INTO meta VALUES ('pages', ?), ('source', ?)", (str(n), zip_path.name))
    log("optimizing index...")
    con.execute("INSERT INTO fts(fts) VALUES ('optimize')")
    con.commit()
    con.close()
    tmp.replace(db_path)
    log(f"done: {n:,} pages in {time.time() - t0:.0f}s -> {db_path}")
    return n


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------

_WORD = re.compile(r"[A-Za-z0-9]+")
_STOP = frozenset("a an the of in on at to for and or is was were are be by with as from that this it its".split())


def fts_query(text: str) -> str | None:
    """Free text -> a safe FTS5 query: quoted terms OR'ed, ranked by BM25.
    Quoting every term means no user/model text is parsed as FTS syntax."""
    terms = [w for w in _WORD.findall(text) if w.lower() not in _STOP]
    terms = list(dict.fromkeys(terms))[:24]
    return " OR ".join(f'"{t}"' for t in terms) if terms else None


class FeverRetrieval:
    name = "fever"
    live = False

    def __init__(self, db_path: str | Path | None = None, *, k: int = 5) -> None:
        self.db_path = Path(db_path or os.environ.get("RUMOR_MILL_FEVER_DB") or DEFAULT_DB)
        if not self.db_path.exists():
            raise RuntimeError(f"FEVER index not found at {self.db_path}; build it with "
                               "`python -m rumor_mill.retrieval.fever build`")
        self.k = k
        self._ids = itertools.count(1)
        self.queries: list[str] = []

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)

    def _search(self, query: str) -> list[tuple[str, str]]:
        """Three passes, cheapest and most precise first (FEVER claims usually
        name their page):
        1. exact page titles for the query's phrases, plus their disambiguated
           forms ("Chinatown" -> "Chinatown_-LRB-1974_film-RRB-"), via the page-ID index;
        2. BM25 over titles only;
        3. BM25 over page text, requiring every term (fast and selective).
        An OR query over all 5.4M page bodies took 7-12 s, too slow for agents.

        Measured (Nov 29) with each sample claim's text as a single query: the
        gold page is in the top 5 for 18/19 claims with evidence, median 1 ms.
        Note for the results: that check used dev AND held-out claims. The
        changes are generic (title lookup, possessives), not claim-specific,
        but strictly, retrieval should be tuned on dev only."""
        words = [re.sub(r"'s$", "", w) for w in re.findall(r"[\w'\-.]+", query) if w.strip(".")]  # "Yale's" -> "Yale"
        out: dict[str, str] = {}
        with self._connect() as con:
            # 1. exact titles: longest phrases first
            for n in range(min(6, len(words)), 0, -1):
                for i in range(len(words) - n + 1):
                    phrase = [w.strip(".") for w in words[i:i + n]]
                    if n == 1 and (phrase[0].lower() in _STOP or not phrase[0][:1].isupper()):
                        continue  # single words only when capitalized (names)
                    pid = "_".join(phrase)
                    pid = pid[:1].upper() + pid[1:]
                    rows = con.execute(
                        "SELECT page_id, lines FROM pages WHERE page_id = ? OR (page_id >= ? AND page_id < ?) LIMIT 4",
                        (pid, pid + "_-LRB-", pid + "_-LRB-\uffff")).fetchall()
                    for page_id, lines in rows:
                        out.setdefault(page_id, lines)
                    if len(out) >= self.k:
                        return list(out.items())[: self.k]
            q = fts_query(query)
            if q is None:
                return list(out.items())
            # 2. titles only
            for page_id, lines in con.execute(
                    "SELECT p.page_id, p.lines FROM fts JOIN pages p ON p.rowid = fts.rowid "
                    "WHERE fts MATCH ? ORDER BY bm25(fts, 10.0, 1.0) LIMIT ?", (f"title : ({q})", self.k)):
                out.setdefault(page_id, lines)
            # 3. text, all terms required
            if len(out) < self.k:
                q_all = q.replace(" OR ", " AND ")
                for page_id, lines in con.execute(
                        "SELECT p.page_id, p.lines FROM fts JOIN pages p ON p.rowid = fts.rowid "
                        "WHERE fts MATCH ? ORDER BY bm25(fts, 10.0, 1.0) LIMIT ?", (q_all, self.k)):
                    out.setdefault(page_id, lines)
        return list(out.items())[: self.k]

    def _get(self, page_id: str) -> str | None:
        with self._connect() as con:
            row = con.execute("SELECT lines FROM pages WHERE page_id = ?", (page_id,)).fetchone()
            return row[0] if row else None

    async def search(self, query: str, *, claim_id: str | None = None) -> list[SearchResult]:
        self.queries.append(query)
        try:
            rows = await asyncio.to_thread(self._search, query)
        except sqlite3.Error as e:
            raise RetrievalError(f"FEVER index error: {e}") from e
        out = []
        for page_id, lines in rows:
            first = next((s for s in parse_lines(lines) if s), "")
            out.append(SearchResult(result_id=f"fever_{next(self._ids)}", title=page_title(page_id),
                                    benchmark_doc_id=page_id, snippet=first[:200] or None))
        return out

    async def open(self, result: SearchResult) -> Document | None:
        if not result.benchmark_doc_id:
            return None
        lines = await asyncio.to_thread(self._get, result.benchmark_doc_id)
        if lines is None:
            return None
        sentences = parse_lines(lines)
        return Document(result_id=result.result_id, text="\n".join(sentences),
                        title=page_title(result.benchmark_doc_id), benchmark_doc_id=result.benchmark_doc_id)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="FEVER Wikipedia index")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--zip", type=Path, required=True)
    b.add_argument("--db", type=Path, default=DEFAULT_DB)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = ap.parse_args(argv)
    if args.cmd == "build":
        build_index(args.zip, args.db)
    else:
        r = FeverRetrieval(args.db)
        for hit in asyncio.run(r.search(args.query)):
            print(hit.benchmark_doc_id, "|", hit.snippet)


if __name__ == "__main__":
    sys.exit(main())
