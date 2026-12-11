// Graph rebuilt purely from events (FR-22, FR-23). A line-for-line port of
// backend/rumor_mill/graph.py; src/test/graph.test.ts checks that both produce
// the same graph for the recorded fixture, so live view, replay, and
// GET /graph always agree (AC-6).

import type { Graph, GraphEdge, GraphNode, RumorEvent } from "./types";

export const CLAIM = "claim";

export function buildGraph(events: RumorEvent[]): Graph {
  const nodes = new Map<string, GraphNode>();
  const edges = new Map<string, GraphEdge>();
  const assessments = new Map<string, number>();
  const current = new Map<string, string>();

  const node = (id: string, type: GraphNode["type"], seq: number, data: Record<string, any>) => {
    const existing = nodes.get(id);
    if (existing) Object.assign(existing.data, data);
    else nodes.set(id, { id, type, sequence: seq, data: { ...data } });
  };
  const edge = (type: GraphEdge["type"], source: string, target: string, seq: number, data: Record<string, any> = {}) => {
    const id = `${type}:${source}->${target}`;
    if (!edges.has(id)) edges.set(id, { id, type, source, target, sequence: seq, data });
  };
  const agent = (role: string, seq: number) => {
    const id = `agent:${role}`;
    node(id, "agent", seq, { role });
    return id;
  };
  const assessment = (role: string, seq: number, data: Record<string, any>) => {
    const n = (assessments.get(role) ?? 0) + 1;
    assessments.set(role, n);
    const id = `assessment:${role}:${n}`;
    node(id, "assessment", seq, { agent: role, ...data });
    current.set(role, id);
    return id;
  };

  for (const ev of events) {
    const p = ev.payload;
    const seq = ev.sequence;
    const who = ev.agent_id;
    switch (ev.event_type) {
      case "investigation_started":
        node(CLAIM, "claim", seq, { text: p.claim });
        break;
      case "document_retrieved":
        node(p.source.id, "source", seq, { ...p.source });
        edge("RETRIEVED", agent(who, seq), p.source.id, seq);
        break;
      case "evidence_added": {
        const e = p.evidence;
        node(e.id, "evidence", seq, { ...e });
        edge("CONTAINS", e.source_id, e.id, seq);
        if (e.stance === "supports") edge("SUPPORTS", e.id, CLAIM, seq);
        else if (e.stance === "refutes") edge("REFUTES", e.id, CLAIM, seq);
        break;
      }
      case "hard_check_result":
        node(p.evidence_id, "evidence", seq, {
          hard_checks: p.result, eligible: p.eligible, exclusion_reason: p.exclusion_reason ?? null,
        });
        break;
      case "evidence_rated":
        node(p.evidence_id, "evidence", seq, { ratings: p.ratings });
        break;
      case "position_stated": {
        const id = assessment(who, seq, { ...p.position, stage: p.stage });
        edge("STATES", agent(who, seq), id, seq);
        for (const evId of p.position.evidence_ids) edge("CITES", id, evId, seq);
        break;
      }
      case "position_revised": {
        const prev = current.get(who);
        const id = assessment(who, seq, { ...p.revised, round: p.round ?? null });
        edge("STATES", agent(who, seq), id, seq);
        if (prev) edge("REVISES", id, prev, seq);
        for (const evId of p.revised.evidence_ids) edge("CITES", id, evId, seq);
        break;
      }
      case "debate_message": {
        const m = p.message;
        if (m.requested_action === "challenge") {
          for (const evId of m.evidence_ids) {
            edge("CHALLENGES", agent(m.sender, seq), evId, seq, { message_id: p.message_id, argument: m.argument });
          }
        }
        break;
      }
      case "verdict_issued": {
        const v = p.verdict;
        node("verdict", "assessment", seq, { agent: who, verdict: true, ...v });
        edge("STATES", agent(who, seq), "verdict", seq);
        for (const evId of v.citations) edge("CITES", "verdict", evId, seq);
        break;
      }
      case "citation_rejected":
        if (nodes.has(p.evidence_id)) node(p.evidence_id, "evidence", seq, { citation_rejected: p.reason });
        break;
    }
  }
  const live = [...edges.values()].filter((e) => nodes.has(e.source) && nodes.has(e.target));
  return { nodes: [...nodes.values()], edges: live };
}

export function parseJsonl(text: string): RumorEvent[] {
  return text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l) as RumorEvent);
}
