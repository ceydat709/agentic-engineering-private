"""Fan-in verification gate. Independent of the workers: it trusts neither their
labels nor their quotes. For each worker result it checks, in code:

1. the worker produced a verdict (not inconclusive, not failed);
2. a supported / refuted / conflicting verdict cites at least one passage;
3. every cited passage is found in a document that worker's *tools* retrieved
   (artifacts saved by control-plane code, never by a model).

Then it decides:
- accepted: every requested worker passed, and all give the same label, and no worker
  raised a review flag (e.g. its adjudicator overruled a unanimous debate);
- needs_review: anything else, with the reasons; a person decides (human escalation).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..checks.hard import find_quote
from .workers import WorkerResult

NEEDS_CITATION = {"supported", "refuted", "conflicting_evidence"}
REVIEW_FLAGS = {"adjudicator_overruled"}


@dataclass
class WorkerCheck:
    worker: str
    passed: bool
    label: str | None
    problems: list[str] = field(default_factory=list)


@dataclass
class GateDecision:
    status: str  # accepted | needs_review
    label: str | None
    reason: str
    checks: list[WorkerCheck]


def check_worker(result: WorkerResult | None, texts: dict[str, str], worker: str, error: str | None = None) -> WorkerCheck:
    if result is None:
        return WorkerCheck(worker, False, None, [f"no result ({error or 'worker failed'})"])
    label = str(result.label) if result.label else None
    problems: list[str] = []
    if result.status != "succeeded" or label is None:
        problems.append("no verdict (inconclusive)")
    elif label in NEEDS_CITATION and not result.citations:
        problems.append(f"a {label} verdict without citations")
    for c in result.citations:
        text = texts.get(c.source_ref)
        if text is None:
            problems.append(f"cites {c.source_ref!r}, which its tools never retrieved")
        elif not find_quote(text, c.quote):
            problems.append(f"quote not found in {c.source_ref!r}: {c.quote[:80]!r}")
    return WorkerCheck(worker, not problems, label, problems)


def decide(requested: list[str], results: dict[str, WorkerResult | None], texts: dict[str, dict[str, str]],
           errors: dict[str, str] | None = None) -> GateDecision:
    errors = errors or {}
    checks = [check_worker(results.get(w), texts.get(w, {}), w, errors.get(w)) for w in requested]
    failed = [c for c in checks if not c.passed]
    flags = sorted({f for w in requested if results.get(w) for f in results[w].flags} & REVIEW_FLAGS)
    labels = {c.label for c in checks}
    if failed:
        reason = "; ".join(f"{c.worker}: {', '.join(c.problems)}" for c in failed)
        return GateDecision("needs_review", None, f"failed verification: {reason}", checks)
    if len(labels) > 1:
        reason = ", ".join(f"{c.worker} says {c.label}" for c in checks)
        return GateDecision("needs_review", None, f"workers disagree: {reason}", checks)
    if flags:
        return GateDecision("needs_review", next(iter(labels)), f"review flag: {', '.join(flags)}", checks)
    label = next(iter(labels))
    if len(requested) == 1:
        return GateDecision("accepted", label, f"{requested[0]} verified: {label}; all citations checked", checks)
    return GateDecision("accepted", label, f"{' and '.join(requested)} agree on {label}; all citations verified", checks)
