// The report derived from events (FR-25), so live view, replay and the fixture
// all use one path. Citations come only from verdict_issued, whose citations
// the backend has already validated (NFR-2); we re-check that each one
// resolves to an eligible evidence node before showing it.
import type { Graph, Position, RumorEvent, Status, Verdict } from "./types";

export interface Citation {
  evidenceId: string;
  quote: string;
  stance: string;
  location: Record<string, any>;
  ratings: Record<string, any> | null;
  source: Record<string, any> | null;
}

export interface DerivedReport {
  claim: string | null;
  status: Status | null;
  statusReason: string | null;
  verdict: Verdict | null;
  citations: Citation[];
  finalPositions: Record<string, Position>;
  disagree: boolean;
  missingRoles: string[];
  rejected: { evidence_id: string; reason: string }[];
  excluded: { id: string; quote: string; reason: string | null }[];
  limits: { stage: string; limit: string; value: number }[];
  usage: Record<string, number> | null;
}

export function deriveReport(events: RumorEvent[], graph: Graph): DerivedReport {
  const nodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const r: DerivedReport = {
    claim: null, status: null, statusReason: null, verdict: null, citations: [], finalPositions: {},
    disagree: false, missingRoles: [], rejected: [], excluded: [], limits: [], usage: null,
  };
  for (const e of events) {
    const p = e.payload;
    switch (e.event_type) {
      case "investigation_started": r.claim = p.claim; break;
      case "status_changed": r.status = p.status; r.statusReason = p.reason ?? null; if (p.usage) r.usage = p.usage; break;
      case "position_stated": r.finalPositions[e.agent_id] = p.position; break;
      case "position_revised": r.finalPositions[e.agent_id] = p.revised; break;
      case "verdict_issued": r.verdict = p.verdict; break;
      case "citation_rejected": r.rejected.push(p as any); break;
      case "limit_reached": r.limits.push(p as any); break;
      case "agent_failed":
        if ((p.stage === "first_pass" || e.agent_id === "adjudicator") && !r.missingRoles.includes(e.agent_id)) {
          r.missingRoles.push(e.agent_id);
        }
        break;
    }
  }
  for (const id of r.verdict?.citations ?? []) {
    const ev = nodes.get(id);
    if (!ev || ev.type !== "evidence" || ev.data.eligible === false) continue;
    const src = nodes.get(ev.data.source_id);
    r.citations.push({
      evidenceId: id, quote: ev.data.quote, stance: ev.data.stance, location: ev.data.location ?? {},
      ratings: ev.data.ratings ?? null, source: src ? src.data : null,
    });
  }
  for (const n of graph.nodes) {
    if (n.type === "evidence" && n.data.eligible === false) {
      r.excluded.push({ id: n.id, quote: n.data.quote, reason: n.data.exclusion_reason ?? null });
    }
  }
  r.disagree = new Set(Object.values(r.finalPositions).map((p) => p.label)).size > 1;
  return r;
}
