// REST + SSE client for the backend (see the API table in the README).
import type { EventType, RumorEvent, Summary } from "./types";
import { TERMINAL } from "./types";

const EVENT_TYPES: EventType[] = [
  "investigation_started", "stage_started", "stage_finished", "search_issued", "document_retrieved",
  "evidence_added", "hard_check_result", "evidence_rated", "position_stated", "debate_message",
  "position_revised", "recheck_requested", "limit_reached", "verdict_issued", "citation_rejected",
  "agent_failed", "status_changed",
];

async function json<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail: any = resp.statusText;
    try {
      detail = (await resp.json()).detail ?? detail;
    } catch { /* not JSON */ }
    const msg = typeof detail === "string" ? detail : detail?.error ?? JSON.stringify(detail);
    throw new Error(`${resp.status}: ${msg}`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  start: (claim: string, original_url?: string) =>
    fetch("/api/investigations", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ claim, original_url: original_url || null }),
    }).then((r) => json<{ id: string }>(r)),
  list: () => fetch("/api/investigations").then((r) => json<Summary[]>(r)),
  get: (id: string) => fetch(`/api/investigations/${id}`).then((r) => json<Summary>(r)),
  cancel: (id: string) => fetch(`/api/investigations/${id}/cancel`, { method: "POST" }).then((r) => json<Summary>(r)),
  extract: (url: string) =>
    fetch("/api/claims/extract", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ url }),
    }).then((r) => json<{ url: string; title: string | null; claim: string | null; quote: string | null; reason: string }>(r)),
};

/** Stream an investigation's events. On any connection error the stream is
 *  reopened after the last event received (`?after=N`), so nothing is missed
 *  or repeated; the caller still dedupes by sequence. Closes after the final
 *  status. `drop()` cuts the connection on purpose (used by the AC-6 test). */
export function streamEvents(
  id: string,
  onEvent: (e: RumorEvent) => void,
  onState: (s: "open" | "reconnecting" | "closed") => void,
): { close: () => void; drop: () => void } {
  let es: EventSource | null = null;
  let lastSeq = 0;
  let closed = false;
  let retry: ReturnType<typeof setTimeout> | null = null;

  const close = () => {
    if (closed) return;
    closed = true;
    if (retry) clearTimeout(retry);
    es?.close();
    onState("closed");
  };
  const reconnect = () => {
    if (closed) return;
    es?.close();
    onState("reconnecting");
    retry = setTimeout(connect, 1000);
  };
  function connect() {
    if (closed) return;
    es = new EventSource(`/api/investigations/${id}/events?after=${lastSeq}`);
    es.onopen = () => onState("open");
    es.onerror = reconnect; // our own retry, so resume always uses the last sequence we processed
    for (const t of EVENT_TYPES) {
      es.addEventListener(t, (msg) => {
        const ev = JSON.parse((msg as MessageEvent).data) as RumorEvent;
        lastSeq = Math.max(lastSeq, ev.sequence);
        onEvent(ev);
        if (ev.event_type === "status_changed" && TERMINAL.includes(ev.payload.status)) close();
      });
    }
  }
  connect();
  return { close, drop: reconnect };
}

// ---- control plane (/api/control): two workers, a fan-in gate, human review ----
export type WorkerRun = {
  worker: string; attempt: number; status: string; label: string | null; error: string | null; trace_ref: string | null;
};
export type ControlJob = {
  id: string; claim: string; status: string; decision_label: string | null; decision_reason: string | null;
  attempts: number; created_at: string; updated_at: string; workers: WorkerRun[];
};
export type ControlCitation = { quote: string; verified_in: string; url?: string | null; title?: string | null };
export type ControlResult = WorkerRun & {
  rationale: string | null; flags: string[]; cost_usd: number | null; citations: ControlCitation[];
};
export type Review = {
  job_id: string; reason: string; created_at: string; resolved_label: string | null; reviewer: string | null;
  note: string | null; resolved_at: string | null;
};
export type ControlJobDetail = ControlJob & { results: ControlResult[]; review: Review | null };
export type Ledger = {
  by_worker: { worker: string; runs: number; cost_usd: number | null }[];
  spent_usd: number; budget_usd: number | null; stopped_reason: string | null;
};

const post = (url: string, body?: unknown) =>
  fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: body ? JSON.stringify(body) : undefined });

export const control = {
  submit: (claim: string) => post("/api/control/jobs", { claim }).then((r) => json<{ id: string }>(r)),
  jobs: () => fetch("/api/control/jobs").then((r) => json<ControlJob[]>(r)),
  job: (id: string) => fetch(`/api/control/jobs/${id}`).then((r) => json<ControlJobDetail>(r)),
  kill: (id: string) => post(`/api/control/jobs/${id}/kill`).then((r) => json<ControlJob>(r)),
  resume: (id: string) => post(`/api/control/jobs/${id}/resume`).then((r) => json<ControlJob>(r)),
  resolve: (id: string, label: string, reviewer: string, note: string) =>
    post(`/api/control/reviews/${id}`, { label, reviewer, note }).then((r) => json<ControlJob>(r)),
  ledger: () => fetch("/api/control/ledger").then((r) => json<Ledger>(r)),
};
