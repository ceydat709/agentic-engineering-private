"""The report: verdict, resolved citations, disagreements, excluded evidence (FR-25)."""

from __future__ import annotations

from typing import Any

from .events import EventType
from .schemas import AgentRole
from .store import Store


def build_report(store: Store, investigation_id: str) -> dict[str, Any] | None:
    inv = store.get_investigation(investigation_id)
    if inv is None:
        return None
    evidence = {e.id: e for e in store.list_evidence(investigation_id)}

    def source_meta(source_id: str) -> dict[str, Any] | None:
        found = store.get_source(investigation_id, source_id)
        if not found:
            return None
        s = found[0]
        return {"id": s.id, "url": s.url, "benchmark_doc_id": s.benchmark_doc_id, "title": s.title,
                "published_at": s.published_at and s.published_at.isoformat(),
                "retrieved_at": s.retrieved_at.isoformat(), "available": s.available}

    citations = []
    verdict = inv.verdict
    if verdict:
        for ev_id in verdict["citations"]:
            e = evidence.get(ev_id)
            # Only validated citations are stored on the verdict; this guard
            # keeps the report honest even if storage were edited by hand.
            if e is None or not e.eligible:
                continue
            citations.append({
                "evidence_id": e.id, "quote": e.quote, "stance": e.stance,
                "location": e.location.model_dump(exclude_none=True),
                "ratings": e.ratings and e.ratings.model_dump(mode="json"),
                "source": source_meta(e.source_id),
            })

    events = store.events(investigation_id)
    final_positions: dict[str, Any] = {}
    missing_roles: list[str] = []
    rejected: list[dict[str, str]] = []
    for ev in events:
        if ev.event_type == EventType.POSITION_STATED:
            final_positions[ev.agent_id] = ev.payload["position"]
        elif ev.event_type == EventType.POSITION_REVISED:
            final_positions[ev.agent_id] = ev.payload["revised"]
        elif ev.event_type == EventType.AGENT_FAILED and ev.agent_id not in missing_roles:
            if ev.payload["stage"] == "first_pass" or ev.agent_id == AgentRole.ADJUDICATOR:
                missing_roles.append(ev.agent_id)
        elif ev.event_type == EventType.CITATION_REJECTED:
            rejected.append(ev.payload)
    labels = {p["label"] for p in final_positions.values()}

    return {
        "investigation_id": inv.id,
        "claim": inv.claim,
        "status": inv.status,
        "status_reason": inv.status_reason,
        "verdict": verdict and {k: verdict[k] for k in ("label", "qualifications", "uncertainty", "unresolved_disagreements")},
        "citations": citations,
        "final_positions": final_positions,
        "investigators_disagree": len(labels) > 1,
        "missing_roles": missing_roles,
        "rejected_citations": rejected,
        "excluded_evidence": [
            {"evidence_id": e.id, "quote": e.quote, "reason": e.exclusion_reason, "source": source_meta(e.source_id)}
            for e in evidence.values() if not e.eligible
        ],
        "usage": inv.usage,
    }
