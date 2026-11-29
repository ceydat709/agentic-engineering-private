"""The interface every retrieval adapter implements.

Part 1 owns this interface; Part 3 writes the real adapters (web, FEVER,
AVeriTeC). Adapters only read. They never see gold labels, and benchmark
adapters never call live search (FR-28, AC-8).

Agents never get document text from a search snippet: they must `open` a
result, and only opened text can become evidence (FR-5).

Benchmark adapters (FEVER, AVeriTeC) MUST:
- set Document.benchmark_doc_id (FEVER: the Wikipedia page ID), and
- return Document.text with exactly one sentence per line, line N being
  sentence N (use an empty line for a missing sentence number).
The orchestrator derives each quote's page and sentence ID from that, which
the FEVER evidence score needs. Quotes spanning lines are recorded with the
first line's sentence ID.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


class RetrievalError(RuntimeError):
    """A search or fetch failed after the adapter's own transport retries."""


@dataclass(frozen=True)
class SearchResult:
    result_id: str  # unique within one investigation; agents pass it to open()
    title: str | None = None
    url: str | None = None  # web
    benchmark_doc_id: str | None = None  # FEVER page ID / AVeriTeC doc ID
    snippet: str | None = None  # display only


@dataclass(frozen=True)
class Sentence:
    """A located passage. FEVER sets sentence_id; web sets char offsets."""

    text: str
    sentence_id: int | None = None
    char_start: int | None = None
    char_end: int | None = None


@dataclass(frozen=True)
class Document:
    result_id: str
    text: str  # full extracted text; quote checks run against exactly this
    title: str | None = None
    url: str | None = None
    canonical_url: str | None = None
    benchmark_doc_id: str | None = None
    published_at: datetime | None = None
    sentences: tuple[Sentence, ...] = field(default_factory=tuple)  # optional segmentation


class RetrievalAdapter(Protocol):
    name: str  # "web", "fever", "averitec", "fake"
    live: bool  # True only for the web adapter; benchmark runs must use live=False

    async def search(self, query: str, *, claim_id: str | None = None) -> list[SearchResult]:
        """Return up to ~5 results. claim_id scopes per-claim stores (AVeriTeC)."""
        ...

    async def open(self, result: SearchResult) -> Document | None:
        """Fetch the full document. None means unavailable (marks the source
        unavailable; its evidence can't be cited). Raise RetrievalError on
        transport failure after retries."""
        ...
