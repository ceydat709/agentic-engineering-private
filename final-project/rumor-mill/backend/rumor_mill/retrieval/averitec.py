"""AVeriTeC retrieval: BM25 over one claim's knowledge store (FR-28).

The knowledge store is the per-claim set of pages the AVeriTeC organizers
collected, published on the public Hugging Face *model* repo `chenxwh/AVeriTeC`
(data_store/knowledge_store/dev_knowledge_store.zip; not in git).
`python -m bench.fetch_averitec_store` downloads just the sampled claims.
One file per claim:

    <store_dir>/<claim_id>.json   JSON lines: {"url": ..., "url2text": [sentence, ...], ...}

Set RUMOR_MILL_AVERITEC_STORE to the folder for the split (e.g. .../knowledge_store/dev).

Leakage guards (design: answer leakage):
- Only that claim's store is searchable; there is no live search.
- Pages matching the claim's fact-checking article (passed in as
  exclude_urls by the sample builder) are dropped, including archived copies
  (web.archive.org/.../<url>), so agents can't read the verdict.

Documents follow the benchmark contract in base.py: one sentence per line,
benchmark_doc_id = the page URL.
"""

from __future__ import annotations

import itertools
import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from ..checks import canonical_url
from .base import Document, SearchResult

DEFAULT_STORE = Path(__file__).resolve().parents[3] / "data" / "averitec" / "knowledge_store" / "dev"
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset("a an the of in on at to for and or is was were are be by with as from that this it its".split())
_ARCHIVE = re.compile(r"^https?://web\.archive\.org/web/[^/]+/(.+)$")


def _tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


def _unarchive(url: str) -> str:
    m = _ARCHIVE.match(url or "")
    return m.group(1) if m else url


def _key(url: str) -> str | None:
    return canonical_url(_unarchive(url))


class AveritecRetrieval:
    name = "averitec"
    live = False

    def __init__(self, claim_id: str, store_dir: str | Path | None = None, *,
                 exclude_urls: tuple[str, ...] | list[str] = (), k: int = 5) -> None:
        store = Path(store_dir or os.environ.get("RUMOR_MILL_AVERITEC_STORE") or DEFAULT_STORE)
        path = store / f"{claim_id}.json"
        if not path.exists():
            raise RuntimeError(f"no AVeriTeC knowledge store file for claim {claim_id} at {path}")
        blocked = {_key(u) for u in exclude_urls if u and u != "None"}
        self.k = k
        self.docs: list[tuple[str, list[str]]] = []
        self.excluded = 0
        seen: set[str] = set()
        # Split on "\n" only: scraped text holds raw U+2028/U+0085 inside JSON
        # strings, which str.splitlines() would treat as line breaks.
        for line in path.read_text(errors="ignore").split("\n"):
            if not line.strip():
                continue
            d = json.loads(line)
            # One sentence per line (base.py contract): flatten any line breaks inside a sentence.
            url = d.get("url")
            sents = [" ".join(s.split()) for s in d.get("url2text") or [] if s and s.strip()]
            if not url or not sents:
                continue
            key = _key(url)
            if key in blocked:
                self.excluded += 1
                continue
            if key in seen:
                continue
            seen.add(key)
            self.docs.append((url, sents))
        # BM25 over this claim's pages only (a few hundred at most, so in memory).
        self._tf = [Counter(_tokens(" ".join(s))) for _, s in self.docs]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(self.docs)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self._ids = itertools.count(1)
        self._by_url = {u: s for u, s in self.docs}
        self.queries: list[str] = []

    def _score(self, q: list[str], i: int, k1: float = 1.5, b: float = 0.75) -> float:
        tf, dl = self._tf[i], self._len[i]
        return sum(self._idf.get(t, 0.0) * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * dl / (self._avg or 1)))
                   for t in q if t in tf)

    async def search(self, query: str, *, claim_id: str | None = None) -> list[SearchResult]:
        self.queries.append(query)
        q = _tokens(query)
        ranked = sorted(((self._score(q, i), i) for i in range(len(self.docs))), reverse=True)
        out = []
        for score, i in ranked[: self.k]:
            if score <= 0:
                break
            url, sents = self.docs[i]
            out.append(SearchResult(result_id=f"avt_{next(self._ids)}", title=sents[0][:120], url=url,
                                    benchmark_doc_id=url, snippet=" ".join(sents)[:200]))
        return out

    async def open(self, result: SearchResult) -> Document | None:
        sents = self._by_url.get(result.benchmark_doc_id or result.url or "")
        if sents is None:
            return None
        url = result.benchmark_doc_id or result.url
        return Document(result_id=result.result_id, text="\n".join(sents), title=result.title, url=url,
                        canonical_url=_key(url), benchmark_doc_id=url)
