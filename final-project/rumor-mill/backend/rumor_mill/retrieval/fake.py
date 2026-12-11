"""A scriptable, offline retrieval adapter for tests and development.

    corpus = FakeRetrieval({
        "eiffel": [FakeDoc("Eiffel Tower", "The tower was completed in 1889.")],
    })

search() returns every doc whose keyword appears in the query (case-
insensitive), or the `default` docs. Every query and open is recorded.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import datetime

from .base import Document, SearchResult


@dataclass(frozen=True)
class FakeDoc:
    title: str
    text: str
    url: str | None = None
    published_at: datetime | None = None
    available: bool = True


class FakeRetrieval:
    name = "fake"

    def __init__(
        self,
        corpus: dict[str, list[FakeDoc]] | None = None,
        default: list[FakeDoc] | None = None,
        live: bool = False,
    ) -> None:
        self.corpus = corpus or {}
        self.default = default or []
        self.live = live
        self.queries: list[str] = []
        self.opened: list[str] = []
        self._ids = itertools.count(1)
        self._docs: dict[str, FakeDoc] = {}

    async def search(self, query: str, *, claim_id: str | None = None) -> list[SearchResult]:
        self.queries.append(query)
        q = query.lower()
        docs = [d for key, ds in self.corpus.items() if key.lower() in q for d in ds] or self.default
        results = []
        for d in docs:
            rid = f"res_{next(self._ids)}"
            self._docs[rid] = d
            url = d.url or f"https://example.org/fake/{abs(hash(d.title)) % 10_000}"
            results.append(SearchResult(result_id=rid, title=d.title, url=url, snippet=d.text[:80]))
        return results

    async def open(self, result: SearchResult) -> Document | None:
        self.opened.append(result.result_id)
        d = self._docs.get(result.result_id)
        if d is None or not d.available:
            return None
        return Document(
            result_id=result.result_id,
            text=d.text,
            title=d.title,
            url=result.url,
            canonical_url=result.url,
            published_at=d.published_at,
        )
