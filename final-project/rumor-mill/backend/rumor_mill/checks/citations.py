"""Citation validator: a citation is shown only if it resolves to a stored,
eligible evidence item whose quote is in the retrieved document (NFR-2, AC-3)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..schemas import Evidence
from .hard import find_quote


@dataclass
class CitationCheck:
    valid: list[str] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (evidence_id, reason)

    @property
    def ok(self) -> bool:
        return not self.rejected


def validate_citations(
    citations: list[str],
    get_evidence: Callable[[str], Evidence | None],
    get_content: Callable[[str], str | None],
) -> CitationCheck:
    """Re-check every citation against storage; never trusts earlier flags alone."""
    out = CitationCheck()
    for ev_id in dict.fromkeys(citations):  # dedupe, keep order
        ev = get_evidence(ev_id)
        if ev is None:
            out.rejected.append((ev_id, "unknown_evidence_id"))
            continue
        if not ev.eligible:
            out.rejected.append((ev_id, ev.exclusion_reason or "not_eligible"))
            continue
        content = get_content(ev.source_id)
        if content is None:
            out.rejected.append((ev_id, "source_unavailable"))
        elif not find_quote(content, ev.quote):
            out.rejected.append((ev_id, "quote_not_found"))
        else:
            out.valid.append(ev_id)
    return out
