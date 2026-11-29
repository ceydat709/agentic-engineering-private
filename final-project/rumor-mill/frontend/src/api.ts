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

/** Stream an investigation's events. The browser's EventSource reconnects on
 *  its own and sends Last-Event-ID, so the server resumes after the last event
 *  received; the caller dedupes by sequence. Closes after the final status. */
export function streamEvents(
  id: string,
  onEvent: (e: RumorEvent) => void,
  onState: (s: "open" | "reconnecting" | "closed") => void,
): () => void {
  const es = new EventSource(`/api/investigations/${id}/events`);
  let closed = false;
  const close = () => {
    if (!closed) {
      closed = true;
      es.close();
      onState("closed");
    }
  };
  es.onopen = () => onState("open");
  es.onerror = () => { if (!closed) onState("reconnecting"); };
  for (const t of EVENT_TYPES) {
    es.addEventListener(t, (msg) => {
      const ev = JSON.parse((msg as MessageEvent).data) as RumorEvent;
      onEvent(ev);
      if (ev.event_type === "status_changed" && TERMINAL.includes(ev.payload.status)) close();
    });
  }
  return close;
}
