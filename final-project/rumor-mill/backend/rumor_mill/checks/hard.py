"""Hard checks: quote integrity, availability, duplicates, dates."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..schemas import Evidence, HardCheckResult, Rating, Source

_WS = re.compile(r"\s+")
_TRANSLATE = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "}
)
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|ref|ref_src)$", re.I)


def normalize(text: str) -> str:
    """Whitespace and typographic quotes only. Never changes words, so a
    paraphrase can't pass as a quote."""
    return _WS.sub(" ", text.translate(_TRANSLATE)).strip()


def find_quote(document_text: str, quote: str) -> bool:
    q = normalize(quote)
    return bool(q) and q in normalize(document_text)


def find_span(document_text: str, quote: str) -> tuple[int, int] | None:
    """Character offsets in the ORIGINAL text of the first match of `quote`,
    matched the same way as find_quote (after normalize). None if not found."""
    q = normalize(quote)
    if not q:
        return None
    chars: list[str] = []
    origin: list[int] = []  # origin[k] = index in document_text of normalized char k
    for i, ch in enumerate(document_text.translate(_TRANSLATE)):  # translate is 1:1, so indexes line up
        if _WS.fullmatch(ch):
            if chars and chars[-1] != " ":
                chars.append(" ")
                origin.append(i)
        else:
            chars.append(ch)
            origin.append(i)
    pos = "".join(chars).find(q)
    if pos < 0:
        return None
    return origin[pos], origin[pos + len(q) - 1] + 1


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).encode()).hexdigest()


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k)))
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, query, ""))


def _same_source(a: Source, b: Source) -> bool:
    return a.content_hash == b.content_hash or (
        a.canonical_url is not None and a.canonical_url == b.canonical_url
    )


def run_hard_checks(
    evidence: Evidence,
    source: Source | None,
    content: str | None,
    earlier: Iterable[tuple[Evidence, Source]] = (),
) -> HardCheckResult:
    """Check one evidence item against its stored source.

    A duplicate is an earlier evidence item with the same quote text, or the
    same quote from the same document (by canonical URL or content hash).
    Duplicates stay citable but don't count as independent corroboration.
    """
    available = source is not None and source.available and content is not None
    found = available and find_quote(content, evidence.quote)
    duplicate_of = None
    q = normalize(evidence.quote)
    for other, other_src in earlier:
        if other.id == evidence.id:
            continue
        if normalize(other.quote) == q or (source is not None and _same_source(source, other_src) and q in normalize(other.quote)):
            duplicate_of = other.id
            break
    reason = None
    if not available:
        reason = "source_unavailable"
    elif not found:
        reason = "quote_not_found"
    return HardCheckResult(
        quote_found=found,
        source_available=available,
        duplicate_of=duplicate_of,
        published_at_known=source is not None and source.published_at is not None,
        passed=found and available,
        reason=reason,
    )


def corroboration_counts(evidence: Iterable[Evidence]) -> dict[str, int]:
    """For each eligible evidence item: how many independent eligible items
    share its stance (itself included).

    Code derives this from the duplicate checks plus the Source Evaluator's
    independence ratings (FR-12): duplicates collapse into their original,
    and items rated LOW on independence don't add corroboration.
    """
    items = [e for e in evidence if e.eligible]
    by_id = {e.id: e for e in items}

    def root(e: Evidence) -> str:
        seen = set()
        while e.hard_checks and e.hard_checks.duplicate_of in by_id and e.id not in seen:
            seen.add(e.id)
            e = by_id[e.hard_checks.duplicate_of]
        return e.id

    counts: dict[str, int] = {}
    for e in items:
        groups = {
            root(o)
            for o in items
            if o.stance == e.stance
            and (o.id == e.id or o.ratings is None or o.ratings.independence != Rating.LOW)
        }
        counts[e.id] = len(groups)
    return counts
