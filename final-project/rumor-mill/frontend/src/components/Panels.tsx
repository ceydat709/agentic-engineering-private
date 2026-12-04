// Side panels: timeline, inspector, report.
import type { DerivedReport } from "../report";
import type { Graph, RumorEvent } from "../types";
import { AGENT_TEXT, LABEL_TEXT } from "../types";
import { AGENT_COLOR } from "./GraphView";

const label = (l: string) => LABEL_TEXT[l as keyof typeof LABEL_TEXT] ?? l;
// Publication dates are calendar dates stored as UTC midnight; format in UTC so they don't shift a day.
const fmtDate = (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString(undefined, { timeZone: "UTC" }) : "unknown");

export function describe(e: RumorEvent): string {
  const p = e.payload;
  switch (e.event_type) {
    case "investigation_started": return `Investigation started (${p.config.config_id})`;
    case "stage_started": return `${p.stage.replace("_", " ")} started${p.round ? ` (round ${p.round})` : ""}`;
    case "stage_finished": return `${p.stage.replace("_", " ")} finished${p.round ? ` (round ${p.round})` : ""}: ${p.reason.replaceAll("_", " ")}`;
    case "search_issued": return `Searched “${p.query}” (${p.hits.length} results)`;
    case "document_retrieved": return `Opened ${p.source.title ?? p.source.url ?? p.source.benchmark_doc_id}`;
    case "evidence_added": return `Extracted ${p.evidence.id} (${p.evidence.stance})`;
    case "hard_check_result": return p.eligible ? `${p.evidence_id} passed checks${p.result.duplicate_of ? ` (duplicate of ${p.result.duplicate_of})` : ""}` : `${p.evidence_id} excluded: ${p.exclusion_reason}`;
    case "evidence_rated": return `Rated ${p.evidence_id}${p.ratings.warnings.length ? ` ⚠ ${p.ratings.warnings[0]}` : ""}`;
    case "position_stated": return `Position: ${label(p.position.label)}`;
    case "debate_message": return `→ ${AGENT_TEXT[p.message.target]}: ${p.message.requested_action.replaceAll("_", " ")}: ${p.message.argument}`;
    case "position_revised": return `Revised: ${label(p.previous.label)} → ${label(p.revised.label)}`;
    case "recheck_requested": return `Requested a recheck: ${p.request.reason}`;
    case "limit_reached": return `Limit reached: ${p.limit} (${p.value})`;
    case "verdict_issued": return `Verdict: ${label(p.verdict.label)}`;
    case "citation_rejected": return `Citation ${p.evidence_id} rejected: ${p.reason.replaceAll("_", " ")}`;
    case "agent_failed": return `Failed: ${p.error}${p.will_continue ? " (run continues)" : ""}`;
    case "status_changed": return `Status: ${p.status}${p.reason ? `: ${p.reason}` : ""}`;
  }
}

/** Graph node an event is about, for click-to-select. */
export function focusOf(e: RumorEvent): string | null {
  const p = e.payload;
  switch (e.event_type) {
    case "document_retrieved": return p.source.id;
    case "evidence_added": return p.evidence.id;
    case "hard_check_result": case "evidence_rated": case "citation_rejected": return p.evidence_id;
    case "verdict_issued": return "verdict";
    case "investigation_started": return "claim";
    default: return null;
  }
}

export function Timeline(props: { events: RumorEvent[]; onSelect: (id: string) => void }) {
  if (props.events.length === 0) {
    return <p className="muted">Each search, quote, rating, debate message and verdict appears here as the agents work.</p>;
  }
  return (
    <ol className="timeline">
      {[...props.events].reverse().map((e) => {
        const focus = focusOf(e);
        return (
          <li key={e.sequence} className={`ev ev-${e.event_type}`} onClick={() => focus && props.onSelect(focus)}
            style={{ cursor: focus ? "pointer" : "default" }}>
            <span className="seq">{e.sequence}</span>
            <span className="who" style={{ background: AGENT_COLOR[e.agent_id] ?? "#999" }}>{AGENT_TEXT[e.agent_id] ?? e.agent_id}</span>
            <span className="what">{describe(e)}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Ratings({ r }: { r: any }) {
  if (!r) return <p className="warn">Not rated.</p>;
  return (
    <>
      <table className="kv"><tbody>
        {["relevance", "directness", "independence", "provenance"].map((k) => (
          <tr key={k}><th>{k}</th><td className={`rating-${r[k]}`}>{r[k]}</td></tr>))}
        <tr><th>corroboration</th><td>{r.corroboration_count ?? "–"} independent item(s)</td></tr>
        <tr><th>recency</th><td>{r.recency_days == null ? "–" : `${r.recency_days} days before the claim`}</td></tr>
      </tbody></table>
      {r.warnings?.map((w: string) => <p key={w} className="warn">⚠ {w}</p>)}
    </>
  );
}

export function Inspector(props: { graph: Graph; selected: { kind: "node" | "edge"; id: string } | null; events: RumorEvent[] }) {
  const { graph, selected } = props;
  if (!selected) return <p className="muted">Select a node or edge in the graph.</p>;
  if (selected.kind === "edge") {
    const e = graph.edges.find((x) => x.id === selected.id);
    if (!e) return null;
    return (
      <div className="inspector">
        <h3>{e.type}</h3>
        <p>{e.source} → {e.target}</p>
        {e.data.argument && <blockquote>{e.data.argument}</blockquote>}
        <p className="muted">event #{e.sequence}</p>
      </div>
    );
  }
  const n = graph.nodes.find((x) => x.id === selected.id);
  if (!n) return null;
  const d = n.data;
  const src = n.type === "evidence" ? graph.nodes.find((x) => x.id === d.source_id)?.data : null;
  return (
    <div className="inspector">
      <h3>{n.type === "assessment"
        ? (d.verdict ? "Verdict" : `${AGENT_TEXT[d.agent] ?? d.agent} position`)
        : <>{n.type} {n.id !== n.type ? <code>{n.id}</code> : null}</>}</h3>
      {n.type === "claim" && <p>{d.text}</p>}
      {n.type === "agent" && <p>{AGENT_TEXT[d.role] ?? d.role}</p>}
      {n.type === "source" && <SourceMeta s={d} />}
      {n.type === "evidence" && (
        <>
          <blockquote>“{d.quote}”</blockquote>
          <p>Stance: <b>{d.stance}</b> · found by {AGENT_TEXT[d.retrieved_by]} during {d.stage.replace("_", " ")}</p>
          {d.eligible === false ? <p className="bad">Excluded: {d.exclusion_reason}</p> : d.hard_checks && <p className="good">Passed hard checks{d.hard_checks.duplicate_of ? ` (duplicate of ${d.hard_checks.duplicate_of})` : ""}</p>}
          {d.citation_rejected && <p className="bad">Citation rejected: {d.citation_rejected}</p>}
          <Location loc={d.location} />
          {d.note && <p className="muted">Agent note: {d.note}</p>}
          <h4>Ratings</h4><Ratings r={d.ratings} />
          {src && <><h4>Source</h4><SourceMeta s={src} /></>}
        </>
      )}
      {n.type === "assessment" && (
        <>
          <p><b>{label(d.label)}</b>{d.verdict ? " (verdict)" : ""}</p>
          {d.rationale && <p>{d.rationale}</p>}
          {d.uncertainty && <p><i>{d.uncertainty}</i></p>}
          {d.qualifications?.length > 0 && <ul>{d.qualifications.map((q: string) => <li key={q}>{q}</li>)}</ul>}
          <h4>{d.verdict ? "The verdict rests on" : "Quotes it relies on"}</h4>
          <CitedQuotes ids={d.citations ?? d.evidence_ids ?? []} graph={graph} />
        </>
      )}
      <p className="muted">first seen at event #{n.sequence}</p>
    </div>
  );
}

function CitedQuotes({ ids, graph }: { ids: string[]; graph: Graph }) {
  if (ids.length === 0) return <p className="muted">No quotes cited.</p>;
  return (
    <>
      {ids.map((id) => {
        const ev = graph.nodes.find((x) => x.id === id);
        if (!ev) return <p key={id} className="muted">{id} (hidden by a filter)</p>;
        const src = graph.nodes.find((x) => x.id === ev.data.source_id)?.data;
        let site: string | null = null;
        try { site = src?.url ? new URL(src.url).hostname.replace(/^www\./, "") : src?.benchmark_doc_id ?? null; } catch { site = null; }
        return (
          <div key={id} className={`citation stance-${ev.data.stance}`}>
            <blockquote>“{ev.data.quote}”</blockquote>
            <p className="muted">{ev.data.stance === "context" ? "background" : ev.data.stance}{site ? ` · ${site}` : ""} · found by {AGENT_TEXT[ev.data.retrieved_by] ?? ev.data.retrieved_by}</p>
          </div>
        );
      })}
    </>
  );
}

function Location({ loc }: { loc: any }) {
  if (!loc) return null;
  const parts = [];
  if (loc.page_id) parts.push(`page ${loc.page_id}`);
  if (loc.sentence_id != null) parts.push(`sentence ${loc.sentence_id}`);
  if (loc.char_start != null) parts.push(`chars ${loc.char_start}–${loc.char_end}`);
  return parts.length ? <p className="muted">Location: {parts.join(", ")}</p> : null;
}

function SourceMeta({ s }: { s: any }) {
  if (!s) return null;
  return (
    <table className="kv"><tbody>
      <tr><th>title</th><td>{s.title ?? "–"}</td></tr>
      <tr><th>url</th><td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener">{s.url}</a> : s.benchmark_doc_id}</td></tr>
      <tr><th>published</th><td>{fmtDate(s.published_at)}</td></tr>
      <tr><th>retrieved</th><td>{s.retrieved_at ? new Date(s.retrieved_at).toLocaleString() : "–"}</td></tr>
      {s.available === false && <tr><th>status</th><td className="bad">unavailable</td></tr>}
    </tbody></table>
  );
}

export function ReportView({ r, onSelect }: { r: DerivedReport; onSelect: (id: string) => void }) {
  return (
    <div className="report">
      <div className="verdict-card">
        <h3>Investigation verdict</h3>
        {r.verdict && <div className={`verdict verdict-${r.verdict.label}`}>{label(r.verdict.label)}</div>}
        {r.claim && <p className="claim-text">“{r.claim}”</p>}
      </div>
      {r.verdict ? (
        <>
          <p><b>Uncertainty:</b> {r.verdict.uncertainty}</p>
          {r.verdict.qualifications.length > 0 && <><h4>Qualifications</h4><ul>{r.verdict.qualifications.map((q) => <li key={q}>{q}</li>)}</ul></>}
          {r.verdict.unresolved_disagreements.length > 0 && <><h4>Unresolved disagreements</h4><ul>{r.verdict.unresolved_disagreements.map((q) => <li key={q}>{q}</li>)}</ul></>}
          <h4>Citations</h4>
          {r.citations.length === 0 && <p className="muted">None.</p>}
          {r.citations.map((c) => (
            <div key={c.evidenceId} className={`citation stance-${c.stance}`}>
              <blockquote>“{c.quote}”</blockquote>
              <button onClick={() => onSelect(c.evidenceId)}>Inspect passage</button>
              <p className="muted">
                {c.evidenceId} · {c.stance} · {c.source?.title ?? c.source?.benchmark_doc_id}
                {c.source?.url && <> · <a href={c.source.url} target="_blank" rel="noreferrer noopener">{new URL(c.source.url).hostname}</a></>}
                {" "}· published {fmtDate(c.source?.published_at)} · retrieved {c.source?.retrieved_at ? new Date(c.source.retrieved_at).toLocaleString() : "–"}
                {c.location?.sentence_id != null && <> · sentence {c.location.sentence_id}</>}
              </p>
              {c.ratings?.warnings?.map((w: string) => <p key={w} className="warn">⚠ {w}</p>)}
            </div>
          ))}
        </>
      ) : (
        <p className="muted">{r.status === "running" || !r.status ? "No verdict yet." : `No verdict: ${r.statusReason ?? r.status}.`}</p>
      )}
      <h4>Final positions {r.disagree && <span className="warn">(investigators disagree)</span>}</h4>
      <ul>{Object.entries(r.finalPositions).map(([a, p]) => <li key={a}><b>{AGENT_TEXT[a] ?? a}:</b> {label(p.label)}: {p.rationale}</li>)}</ul>
      {r.missingRoles.length > 0 && <p className="warn">Missing roles: {r.missingRoles.map((a) => AGENT_TEXT[a] ?? a).join(", ")}</p>}
      {r.excluded.length > 0 && <><h4>Excluded evidence</h4><ul>{r.excluded.map((x) => <li key={x.id} onClick={() => onSelect(x.id)} className="clickable"><code>{x.id}</code> {x.reason}</li>)}</ul></>}
      {r.rejected.length > 0 && <><h4>Rejected citations</h4><ul>{r.rejected.map((x, i) => <li key={i}><code>{x.evidence_id}</code> {x.reason.replaceAll("_", " ")}</li>)}</ul></>}
      {r.limits.length > 0 && <><h4>Limits reached</h4><ul>{r.limits.map((x, i) => <li key={i}>{x.stage.replace("_", " ")}: {x.limit} ({x.value})</li>)}</ul></>}
      {r.usage && <p className="muted">{r.usage.input_tokens + r.usage.output_tokens} tokens · {r.usage.searches} searches · {r.usage.documents} documents</p>}
    </div>
  );
}
