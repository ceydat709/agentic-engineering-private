"""Exact checks done by code, never by a model (FR-11, FR-14, NFR-2)."""

from .hard import (
    canonical_url,
    content_hash,
    corroboration_counts,
    find_quote,
    normalize,
    run_hard_checks,
)
from .citations import CitationCheck, validate_citations

__all__ = [
    "CitationCheck",
    "canonical_url",
    "content_hash",
    "corroboration_counts",
    "find_quote",
    "normalize",
    "run_hard_checks",
    "validate_citations",
]
