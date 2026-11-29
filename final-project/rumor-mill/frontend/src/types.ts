// Mirrors backend/rumor_mill/events.py and schemas.py. Keep in sync with the backend contract.

export type AgentRole =
  | "research" | "skeptic" | "source_evaluator" | "adjudicator" | "single" | "orchestrator" | "claim_extractor";
export type VerdictLabel = "supported" | "refuted" | "conflicting_evidence" | "insufficient_evidence";
export type Status = "running" | "completed" | "failed" | "cancelled" | "inconclusive";
export type Stance = "supports" | "refutes" | "context";
export type Rating = "high" | "medium" | "low" | "unknown";
export type Stage = "first_pass" | "evaluation" | "debate" | "adjudication" | "recheck" | "finish";

export const TERMINAL: Status[] = ["completed", "failed", "cancelled", "inconclusive"];

export type EventType =
  | "investigation_started" | "stage_started" | "stage_finished" | "search_issued" | "document_retrieved"
  | "evidence_added" | "hard_check_result" | "evidence_rated" | "position_stated" | "debate_message"
  | "position_revised" | "recheck_requested" | "limit_reached" | "verdict_issued" | "citation_rejected"
  | "agent_failed" | "status_changed";

export interface PassageLocation {
  page_id: string | null; sentence_id: number | null; char_start: number | null; char_end: number | null;
}
export interface Source {
  id: string; url: string | null; benchmark_doc_id: string | null; canonical_url: string | null;
  title: string | null; published_at: string | null; retrieved_at: string; available: boolean; content_hash: string;
}
export interface HardCheckResult {
  quote_found: boolean; source_available: boolean; duplicate_of: string | null;
  published_at_known: boolean; passed: boolean; reason: string | null;
}
export interface EvidenceRatings {
  relevance: Rating; directness: Rating; independence: Rating; provenance: Rating;
  warnings: string[]; corroboration_count: number | null; recency_days: number | null;
}
export interface Evidence {
  id: string; source_id: string; quote: string; location: PassageLocation; stance: Stance;
  retrieved_by: AgentRole; stage: Stage; note: string | null;
  hard_checks: HardCheckResult | null; ratings: EvidenceRatings | null; eligible: boolean; exclusion_reason: string | null;
}
export interface Position { label: VerdictLabel; rationale: string; evidence_ids: string[] }
export interface DebateMessage {
  sender: AgentRole; target: AgentRole; evidence_ids: string[]; argument: string;
  requested_action: "none" | "challenge" | "follow_up_search" | "concede";
  follow_up_queries: string[]; position_revision: Position | null;
}
export interface Verdict {
  label: VerdictLabel; citations: string[]; qualifications: string[]; uncertainty: string; unresolved_disagreements: string[];
}

export interface RumorEvent {
  sequence: number;
  investigation_id: string;
  event_type: EventType;
  agent_id: AgentRole;
  timestamp: string;
  payload: Record<string, any>; // typed per event_type in events.py; narrowed where used
}

export interface Summary {
  id: string; claim: string; status: Status; status_reason: string | null;
  verdict_label: VerdictLabel | null; created_at: string; updated_at: string;
}

export interface GraphNode {
  id: string; type: "claim" | "agent" | "source" | "evidence" | "assessment"; sequence: number; data: Record<string, any>;
}
export interface GraphEdge {
  id: string;
  type: "RETRIEVED" | "CONTAINS" | "SUPPORTS" | "REFUTES" | "CITES" | "CHALLENGES" | "REVISES" | "STATES";
  source: string; target: string; sequence: number; data: Record<string, any>;
}
export interface Graph { nodes: GraphNode[]; edges: GraphEdge[] }

export interface Report {
  investigation_id: string; claim: string; status: Status; status_reason: string | null;
  verdict: Omit<Verdict, "citations"> | null;
  citations: {
    evidence_id: string; quote: string; stance: Stance; location: Partial<PassageLocation>;
    ratings: EvidenceRatings | null;
    source: { id: string; url: string | null; benchmark_doc_id: string | null; title: string | null;
              published_at: string | null; retrieved_at: string; available: boolean } | null;
  }[];
  final_positions: Record<string, Position>;
  investigators_disagree: boolean;
  missing_roles: string[];
  rejected_citations: { evidence_id: string; reason: string }[];
  excluded_evidence: { evidence_id: string; quote: string; reason: string | null; source: Report["citations"][0]["source"] }[];
  usage: Record<string, number> | null;
}

export const LABEL_TEXT: Record<VerdictLabel, string> = {
  supported: "Supported",
  refuted: "Refuted",
  conflicting_evidence: "Conflicting evidence",
  insufficient_evidence: "Insufficient evidence",
};

export const AGENT_TEXT: Record<string, string> = {
  research: "Research", skeptic: "Skeptic", source_evaluator: "Source Evaluator",
  adjudicator: "Adjudicator", single: "Single agent", orchestrator: "Orchestrator",
};
