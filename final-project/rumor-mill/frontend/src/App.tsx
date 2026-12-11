import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import fixtureText from "../../backend/tests/fixtures/sample_run.jsonl?raw";
import { api, streamEvents } from "./api";
import { ControlView } from "./components/ControlView";
import { GraphLegend, GraphView, STANCE_COLOR, type Filters } from "./components/GraphView";
import { Inspector, ReportView, Timeline } from "./components/Panels";
import { buildGraph, parseJsonl } from "./graph";
import { deriveReport } from "./report";
import type { RumorEvent, Summary } from "./types";
import { AGENT_TEXT, LABEL_TEXT, TERMINAL } from "./types";

type Tab = "timeline" | "inspector" | "report";
type Selection = { kind: "node" | "edge"; id: string } | null;

const ALL_AGENTS = ["research", "skeptic", "single"];
const ALL_STANCES = ["supports", "refutes", "context"];

export default function App() {
  const [events, setEvents] = useState<RumorEvent[]>([]);
  const [invId, setInvId] = useState<string | null>(null);
  const [conn, setConn] = useState<"idle" | "open" | "reconnecting" | "closed">("idle");
  const [cursor, setCursor] = useState<number | null>(null); // null = follow the latest event
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4); // events per second during playback
  const [selected, setSelected] = useState<Selection>(null);
  const [tab, setTab] = useState<Tab>("timeline");
  const [error, setError] = useState<string | null>(null);
  const [past, setPast] = useState<Summary[]>([]);
  const [view, setView] = useState<"investigate" | "control">("investigate");
  const [filters, setFilters] = useState<Filters>({
    agents: new Set(ALL_AGENTS), stances: new Set(ALL_STANCES), showExcluded: true, showSources: false,
  });
  const stream = useRef<{ close: () => void; drop: () => void } | null>(null);
  const reconnects = useRef(0);
  const onConn = useCallback((s: "open" | "reconnecting" | "closed") => {
    if (s === "reconnecting") reconnects.current += 1;
    setConn(s);
  }, []);

  // ---- data --------------------------------------------------------------
  const addEvent = useCallback((ev: RumorEvent) => {
    setEvents((prev) => {
      if (prev.length && ev.sequence <= prev[prev.length - 1].sequence) {
        if (prev.some((p) => p.sequence === ev.sequence)) return prev; // duplicate after reconnect
        return [...prev, ev].sort((a, b) => a.sequence - b.sequence);
      }
      return [...prev, ev];
    });
  }, []);

  const open = useCallback((id: string) => {
    stream.current?.close();
    setEvents([]); setTab("timeline"); setSelected(null); setCursor(null); setPlaying(false); setError(null);
    setInvId(id);
    reconnects.current = 0;
    stream.current = streamEvents(id, addEvent, onConn);
  }, [addEvent, onConn]);

  const refreshPast = useCallback(() => { api.list().then(setPast).catch(() => setPast([])); }, []);
  useEffect(() => { refreshPast(); return () => stream.current?.close(); }, [refreshPast]);

  const loadFixture = () => {
    stream.current?.close();
    setInvId(null); setTab("timeline"); setConn("idle"); setSelected(null); setError(null);
    setEvents(parseJsonl(fixtureText));
    setCursor(0); setPlaying(true); // play it back as if live
  };

  // ---- replay ------------------------------------------------------------
  const maxSeq = events.length ? events[events.length - 1].sequence : 0;
  const shownSeq = cursor ?? maxSeq;
  const shown = useMemo(() => events.filter((e) => e.sequence <= shownSeq), [events, shownSeq]);
  useEffect(() => {
    if (!playing) return;
    if (cursor !== null && cursor >= maxSeq) { setPlaying(false); setCursor(null); return; }
    const t = setTimeout(() => setCursor((c) => (c ?? 0) + 1), 1000 / speed);
    return () => clearTimeout(t);
  }, [playing, cursor, maxSeq, speed]);

  const graph = useMemo(() => buildGraph(shown), [shown]);
  const report = useMemo(() => deriveReport(shown, graph), [shown, graph]);
  const lastEvent = events.at(-1);
  const finished = lastEvent?.event_type === "status_changed" && TERMINAL.includes(lastEvent.payload.status);
  const running = Boolean(invId) && !finished;
  const hasVerdict = Boolean(report.verdict);
  useEffect(() => { if (hasVerdict) setTab("report"); }, [hasVerdict]);
  useEffect(() => { if (report.status && TERMINAL.includes(report.status)) refreshPast(); }, [report.status, refreshPast]);

  // Test hook for the AC-6 browser test: what the UI currently shows.
  useEffect(() => {
    (window as any).__rumorMill = {
      invId, graph, status: report.status, events: shown.length, reconnects: reconnects.current,
      drop: () => stream.current?.drop(),
    };
  }, [invId, graph, report.status, shown.length, conn]);

  const select = (kind: "node" | "edge", id: string) => { setSelected({ kind, id }); setTab("inspector"); };

  const toggle = (key: "agents" | "stances", value: string) => setFilters((f) => {
    const next = new Set(f[key]);
    if (next.has(value)) next.delete(value); else next.add(value);
    return { ...f, [key]: next };
  });

  return (
    <div className="app">
      <header>
        <h1><span className="brand-mark" aria-hidden="true">✳</span>Rumor Mill</h1>
        <ClaimBar disabled={running} onStart={async (claim, url) => {
          try { open((await api.start(claim, url)).id); } catch (e) { setError(String((e as Error).message)); }
        }} onError={setError} />
        <div className="header-right">
          <select aria-label="Past investigations" value={invId ?? ""} onChange={(e) => e.target.value && open(e.target.value)} onFocus={refreshPast}>
            <option value="">Past investigations…</option>
            {past.map((s) => (
              <option key={s.id} value={s.id}>
                {s.status === "completed" && s.verdict_label ? LABEL_TEXT[s.verdict_label] : s.status} · {s.claim.slice(0, 60)}
              </option>
            ))}
          </select>
          <button onClick={loadFixture} title="Play the recorded sample run (no backend needed)">Sample run</button>
          <nav className="views" aria-label="Views">
            <button aria-pressed={view === "investigate"} onClick={() => setView("investigate")}>Investigation</button>
            <button aria-pressed={view === "control"} onClick={() => setView("control")}
              title="Both workers check a claim; a gate verifies; a person decides when they can't agree">Two-worker check</button>
          </nav>
        </div>
      </header>

      {view === "control" && <ControlView onOpenInvestigation={(id) => { setView("investigate"); open(id); }} />}
      {view === "investigate" && <>

      {error && <div className="banner bad" onClick={() => setError(null)}>{error} (click to dismiss)</div>}
      <StatusBanner status={report.status} reason={report.statusReason} conn={conn}
        onCancel={invId && running ? async () => { try { await api.cancel(invId); } catch (e) { setError(String((e as Error).message)); } } : undefined} />

      <main>
        <section className="graph-col">
          <div className="workspace-heading">
            <h2>Evidence graph</h2>
            {graph.nodes.length > 0 && <span className="muted">
              {graph.nodes.filter((node) => node.type === "evidence").length} quotes from {graph.nodes.filter((node) => node.type === "source").length} sources
            </span>}
            <details className="filter-menu">
              <summary>Filters</summary>
          <div className="filters">
            <div className="group"><span>Found by</span>
              {ALL_AGENTS.filter((a) => a !== "single" || graph.nodes.some((n) => n.data.retrieved_by === "single")).map((a) => (
                <label key={a}><input type="checkbox" checked={filters.agents.has(a)} onChange={() => toggle("agents", a)} />{AGENT_TEXT[a]}</label>))}
            </div>
            <div className="group"><span>Stance</span>
              {ALL_STANCES.map((s) => <label key={s}><input type="checkbox" checked={filters.stances.has(s)} onChange={() => toggle("stances", s)} /><i style={{ background: STANCE_COLOR[s] }} />{s === "context" ? "background" : s}</label>)}
            </div>
            <div className="group"><span>Show</span>
              <label><input type="checkbox" checked={filters.showExcluded} onChange={() => setFilters((f) => ({ ...f, showExcluded: !f.showExcluded }))} />excluded</label>
              <label><input type="checkbox" checked={filters.showSources} onChange={() => setFilters((f) => ({ ...f, showSources: !f.showSources }))} />sources</label>
            </div>
          </div>
            </details>
          </div>
          <ol className={`steps ${filters.showSources ? "four" : ""}`} aria-label="How to read the graph">
            {filters.showSources && <li><i>1</i><span><b>Sources</b><span className="step-more">pages the agents opened</span></span></li>}
            <li><i>{filters.showSources ? 2 : 1}</i><span><b>Quotes found</b>{graph.nodes.length > 0 ? <GraphLegend /> : "what each passage says"}</span></li>
            <li><i>{filters.showSources ? 3 : 2}</i><span><b>The claim</b><span className="step-more">what is being checked</span></span></li>
            <li><i>{filters.showSources ? 4 : 3}</i><span><b>What the agents concluded</b>click the verdict to see its quotes</span></li>
          </ol>
          <GraphView graph={graph} filters={filters} selected={selected?.id ?? null} onSelect={select} />
          <div className="replay">
            <button disabled={!maxSeq} onClick={() => { if (cursor !== null && cursor >= maxSeq) setCursor(0); setPlaying((p) => !p); if (cursor === null) setCursor(0); }}>
              {playing ? "Pause" : "Play"}
            </button>
            <input aria-label="Replay position" type="range" min={0} max={maxSeq} value={shownSeq} disabled={!maxSeq}
              onChange={(e) => { setPlaying(false); const v = Number(e.target.value); setCursor(v >= maxSeq ? null : v); }} />
            <span className="muted">{shownSeq}/{maxSeq}</span>
            <select aria-label="Replay speed" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              {[1, 2, 4, 8, 16].map((s) => <option key={s} value={s}>{s}×</option>)}
            </select>
            <button disabled={cursor === null} onClick={() => { setPlaying(false); setCursor(null); }}>Latest</button>
          </div>
        </section>
        <aside>
          <nav>
            {(["timeline", "inspector", "report"] as Tab[]).map((t) => (
              <button key={t} aria-pressed={tab === t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>{t}</button>
            ))}
          </nav>
          <div className="panel">
            {tab === "timeline" && <Timeline events={shown} onSelect={(id) => select("node", id)} />}
            {tab === "inspector" && <Inspector graph={graph} selected={selected} events={shown} />}
            {tab === "report" && <ReportView r={report} onSelect={(id) => select("node", id)} />}
          </div>
        </aside>
      </main>
      </>}
    </div>
  );
}

function ClaimBar(props: { disabled: boolean; onStart: (claim: string, url?: string) => void; onError: (e: string) => void }) {
  const [mode, setMode] = useState<"text" | "url">("text");
  const [text, setText] = useState("");
  const [proposal, setProposal] = useState<{ url: string; claim: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const extract = async () => {
    setBusy(true);
    try {
      const r = await api.extract(text);
      if (!r.claim) props.onError(`No checkable claim found: ${r.reason}`);
      else setProposal({ url: r.url, claim: r.claim });
    } catch (e) { props.onError(String((e as Error).message)); }
    setBusy(false);
  };

  if (proposal) {
    return (
      <div className="claimbar">
        <span className="muted">Proposed claim from the article. Edit if needed, then confirm:</span>
        <input aria-label="Proposed claim" value={proposal.claim} onChange={(e) => setProposal({ ...proposal, claim: e.target.value })} />
        <button onClick={() => { props.onStart(proposal.claim, proposal.url); setProposal(null); setText(""); }}>Confirm and investigate</button>
        <button onClick={() => setProposal(null)}>Cancel</button>
      </div>
    );
  }
  return (
    <form className="claimbar" onSubmit={(e) => { e.preventDefault(); if (mode === "text") { props.onStart(text); setText(""); } else extract(); }}>
      <select aria-label="Input type" value={mode} onChange={(e) => setMode(e.target.value as "text" | "url")}>
        <option value="text">Claim</option>
        <option value="url">Article URL</option>
      </select>
      <input aria-label={mode === "text" ? "Factual claim" : "Article URL"} value={text} onChange={(e) => setText(e.target.value)} disabled={props.disabled || busy}
        placeholder={mode === "text" ? "Enter one factual claim…" : "https://…"} />
      <button type="submit" disabled={props.disabled || busy || text.trim().length < 3}>
        {mode === "text" ? "Investigate" : busy ? "Reading…" : "Extract claim"}
      </button>
    </form>
  );
}

function StatusBanner(props: { status: string | null; reason: string | null; conn: string; onCancel?: () => void }) {
  if (!props.status && !props.onCancel) return null;
  const cls = props.status === "completed" ? "good" : props.status === "running" ? "info" : "bad";
  return (
    <div className={`banner ${cls}`}>
      <span className="dot" />
      <span><b>{props.status ?? "connecting"}</b>{props.reason ? ` · ${props.reason}` : ""}</span>
      {props.conn === "reconnecting" && <span> · reconnecting…</span>}
      {props.onCancel && <button onClick={props.onCancel}>Cancel</button>}
    </div>
  );
}
