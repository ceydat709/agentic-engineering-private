"""Rebuild the evidence graph from events (FR-22, FR-23, AC-6).

Pure function of the event list, so a live client applying events one by
one and a replay of saved events produce the same graph. The frontend
implements the same mapping (see events.py docstring); this version backs
GET /graph and is the reference for the AC-6 comparison.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .events import Event, EventType
from .schemas import RequestedAction, Stance

CLAIM = "claim"


def build_graph(events: Iterable[Event]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}
    assessments: dict[str, int] = {}  # agent -> count, for assessment IDs
    current: dict[str, str] = {}  # agent -> its latest assessment node

    def node(nid: str, kind: str, seq: int, **data: Any) -> None:
        if nid in nodes:
            nodes[nid]["data"].update(data)
        else:
            nodes[nid] = {"id": nid, "type": kind, "sequence": seq, "data": data}

    def edge(kind: str, src: str, dst: str, seq: int, **data: Any) -> None:
        eid = f"{kind}:{src}->{dst}"
        if eid not in edges:
            edges[eid] = {"id": eid, "type": kind, "source": src, "target": dst, "sequence": seq, "data": data}

    def agent(role: str, seq: int) -> str:
        nid = f"agent:{role}"
        node(nid, "agent", seq, role=role)
        return nid

    def assessment(role: str, seq: int, **data: Any) -> str:
        assessments[role] = assessments.get(role, 0) + 1
        nid = f"assessment:{role}:{assessments[role]}"
        node(nid, "assessment", seq, agent=role, **data)
        current[role] = nid
        return nid

    for ev in events:
        p, seq, who = ev.payload, ev.sequence, ev.agent_id
        t = ev.event_type
        if t == EventType.INVESTIGATION_STARTED:
            node(CLAIM, "claim", seq, text=p["claim"])
        elif t == EventType.DOCUMENT_RETRIEVED:
            src = p["source"]
            node(src["id"], "source", seq, **src)
            edge("RETRIEVED", agent(who, seq), src["id"], seq)
        elif t == EventType.EVIDENCE_ADDED:
            e = p["evidence"]
            node(e["id"], "evidence", seq, **e)
            edge("CONTAINS", e["source_id"], e["id"], seq)
            if e["stance"] == Stance.SUPPORTS:
                edge("SUPPORTS", e["id"], CLAIM, seq)
            elif e["stance"] == Stance.REFUTES:
                edge("REFUTES", e["id"], CLAIM, seq)
        elif t == EventType.HARD_CHECK_RESULT:
            node(p["evidence_id"], "evidence", seq, hard_checks=p["result"], eligible=p["eligible"],
                 exclusion_reason=p.get("exclusion_reason"))
        elif t == EventType.EVIDENCE_RATED:
            node(p["evidence_id"], "evidence", seq, ratings=p["ratings"])
        elif t == EventType.POSITION_STATED:
            nid = assessment(who, seq, **p["position"], stage=p["stage"])
            edge("STATES", agent(who, seq), nid, seq)
            for ev_id in p["position"]["evidence_ids"]:
                edge("CITES", nid, ev_id, seq)
        elif t == EventType.POSITION_REVISED:
            prev = current.get(who)
            nid = assessment(who, seq, **p["revised"], round=p.get("round"))
            edge("STATES", agent(who, seq), nid, seq)
            if prev:
                edge("REVISES", nid, prev, seq)
            for ev_id in p["revised"]["evidence_ids"]:
                edge("CITES", nid, ev_id, seq)
        elif t == EventType.DEBATE_MESSAGE:
            m = p["message"]
            if m["requested_action"] == RequestedAction.CHALLENGE:
                for ev_id in m["evidence_ids"]:
                    edge("CHALLENGES", agent(m["sender"], seq), ev_id, seq, message_id=p["message_id"], argument=m["argument"])
        elif t == EventType.VERDICT_ISSUED:
            v = p["verdict"]
            nid = "verdict"
            node(nid, "assessment", seq, agent=who, verdict=True, **v)
            edge("STATES", agent(who, seq), nid, seq)
            for ev_id in v["citations"]:
                edge("CITES", nid, ev_id, seq)
        elif t == EventType.CITATION_REJECTED and p["evidence_id"] in nodes:
            node(p["evidence_id"], "evidence", seq, citation_rejected=p["reason"])

    # An edge may point at an evidence ID that doesn't exist (a rejected
    # citation); drop it rather than draw a dangling edge.
    live_edges = [e for e in edges.values() if e["source"] in nodes and e["target"] in nodes]
    return {"nodes": list(nodes.values()), "edges": live_edges}
