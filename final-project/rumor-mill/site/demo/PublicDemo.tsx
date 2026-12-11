import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import fixtureText from "../../backend/tests/fixtures/sample_run.jsonl?raw";
import benchmarkHtml from "./benchmark-results.html?raw";
import { BenchmarkCases, firstBenchmarkCase, matchBenchmarkCase } from "./BenchmarkCases";
import { api, streamEvents } from "./api";
import { GraphLegend, GraphView, type Filters } from "./components/GraphView";
import { describe, Inspector, ReportView, Timeline } from "./components/Panels";
import { buildGraph, parseJsonl } from "./graph";
import { deriveReport } from "./report";
import { AGENT_TEXT, TERMINAL, type AgentRole, type EventType, type Graph, type RumorEvent } from "./types";

const liveEnabled = import.meta.env.VITE_ENABLE_LIVE_INVESTIGATIONS === "true";
const keylessDemo = import.meta.env.VITE_INVESTIGATION_KEYLESS_DEMO === "true";
const sample = parseJsonl(fixtureText);
const last = sample.at(-1)?.sequence ?? 0;
const roles: { id: AgentRole; task: string }[] = [
  { id: "research", task: "Finds sources and extracts passages." },
  { id: "skeptic", task: "Searches for counterevidence and challenges weak claims." },
  { id: "source_evaluator", task: "Rates the quality and relevance of evidence." },
  { id: "adjudicator", task: "Weighs the evidence and issues a verdict." },
];
const activity: Partial<Record<EventType, string>> = {
  search_issued: "Searching for sources", document_retrieved: "Retrieved a source",
  evidence_added: "Added an evidence passage", evidence_rated: "Rated an evidence passage",
  hard_check_result: "Checked a passage against its source", position_stated: "Stated a position",
  debate_message: "Challenged or discussed evidence", position_revised: "Revised a position",
  verdict_issued: "Issued the verdict", stage_started: "Started a stage", stage_finished: "Finished a stage",
};
const filters: Filters = {
  agents: new Set(roles.map(({ id }) => id).concat("single")),
  stances: new Set(["supports", "refutes", "context"]), showExcluded: true, showSources: false,
};
const checkpoints = [
  { sequence: 15, role: "Research", title: "Sources disagree", detail: "Popular accounts supported the claim, while an astronaut account contradicted it. The research agent initially called the evidence conflicting.", evidence: "ev_1" },
  { sequence: 16, role: "Skeptic", title: "A stronger source contradicts the claim", detail: "The skeptic found a space-agency source that directly addressed naked-eye visibility and said the wall could not be seen unaided.", evidence: "ev_3" },
  { sequence: 30, role: "Skeptic", title: "Two sites repeat the same weak evidence", detail: "The skeptic flagged two supporting passages that repeated the same unsourced sentence. They did not independently corroborate the claim.", evidence: "ev_2" },
  { sequence: 38, role: "Research", title: "New evidence changes the position", detail: "After looking for another independent account, the research agent revised its position from conflicting to refuted.", evidence: "ev_6" },
  { sequence: 50, role: "Adjudicator", title: "The final verdict is refuted", detail: "The adjudicator cited three passages. A long-lens photograph does not establish that something is visible to the naked eye.", evidence: "ev_3" },
];
const mapLabels = ["Sources disagree", "Stronger source", "Duplicate evidence", "Position revised", "Claim refuted"];

function currentCheckpoint(cursor: number) {
  return checkpoints.filter(({ sequence }) => sequence <= cursor).length - 1;
}

function ReasoningMap({ cursor, onJump }: { cursor: number; onJump: (sequence: number) => void }) {
  const active = currentCheckpoint(cursor);
  const node = (index: number) => {
    const { role, sequence } = checkpoints[index];
    return <button className="map-node" data-reached={cursor >= sequence}
      aria-current={active === index ? "step" : undefined} onClick={() => onJump(sequence)}>
      <span>{role}</span><strong>{mapLabels[index]}</strong>
    </button>;
  };
  return <figure className="reasoning-map" aria-labelledby="map-title">
    <figcaption id="map-title">Reasoning map</figcaption>
    <p>Select a node to jump to that moment in the investigation.</p>
    <div className="map-flow">
      {node(0)}
      <div className="map-branch" aria-label="Two findings from the skeptic">{node(1)}{node(2)}</div>
      {node(3)}
      {node(4)}
    </div>
  </figure>;
}

type Tab = "activity" | "inspector" | "report";
type Selection = { kind: "node" | "edge"; id: string } | null;

const examples = [
  { label: "Great Wall", claim: "The Great Wall of China is visible from space with the naked eye." },
  { label: "Octopus hearts", claim: "Octopuses have three hearts." },
  { label: "The Sun", claim: "The Sun is a planet." },
];

function LiveAgentFlow({ events, focused, onFocus }: {
  events: RumorEvent[]; focused: AgentRole | null; onFocus: (role: AgentRole) => void;
}) {
  const active = [...events].reverse().find((event) => roles.some(({ id }) => id === event.agent_id))?.agent_id;
  const finished = events.some((event) => event.event_type === "status_changed" && TERMINAL.includes(event.payload.status));
  const node = (index: number) => {
    const { id, task } = roles[index];
    const lastEvent = events.filter((event) => event.agent_id === id).at(-1);
    const status = finished && lastEvent ? "Finished" : !finished && active === id ? "Active" : lastEvent ? "Participated" : "Waiting";
    return <button className="map-node" aria-pressed={focused === id} data-reached={Boolean(lastEvent)}
      aria-current={!finished && active === id ? "step" : undefined} onClick={() => onFocus(id)}>
      <span>{status}</span><strong>{AGENT_TEXT[id]}</strong><span>{lastEvent ? activity[lastEvent.event_type] ?? describe(lastEvent) : task}</span>
    </button>;
  };
  return <figure className="reasoning-map live-flow" aria-labelledby="live-flow-title">
    <figcaption id="live-flow-title">Agent flow</figcaption>
    <p>Research and Skeptic gather evidence. The evaluator rates it, and the adjudicator decides the verdict. Select an agent to see its activity.</p>
    <div className="map-flow live-map">
      <div className="map-branch" aria-label="Investigators working in parallel">{node(0)}{node(1)}</div>
      {node(2)}{node(3)}
    </div>
  </figure>;
}

function EvidenceNetwork({ graph, selected, onSelect, children }: {
  graph: Graph; selected: string | null; onSelect: (kind: "node" | "edge", id: string) => void; children?: React.ReactNode;
}) {
  const [showSources, setShowSources] = useState(false);
  const [showExcluded, setShowExcluded] = useState(true);
  const graphFilters = useMemo(() => ({ ...filters, showSources, showExcluded }), [showSources, showExcluded]);
  return <section className="optional-graph graph-col" aria-label="Evidence graph">
    <div className="workspace-heading">
      <h2>Evidence graph</h2>
      <span className="muted">{graph.nodes.filter(node => node.type === "evidence").length} quotes from {graph.nodes.filter(node => node.type === "source").length} sources</span>
      <details className="filter-menu">
        <summary>Filters</summary>
        <div className="filters">
          <label><input type="checkbox" checked={showSources} onChange={(event) => setShowSources(event.target.checked)} /> Show sources</label>
          <label><input type="checkbox" checked={showExcluded} onChange={(event) => setShowExcluded(event.target.checked)} /> Show excluded quotes</label>
        </div>
      </details>
    </div>
    <ol className={showSources ? "steps four" : "steps"} aria-label="How to read the graph">
      {showSources && <li><i>1</i><span><b>Sources</b>Pages the agents opened</span></li>}
      <li><i>{showSources ? 2 : 1}</i><span><b>Quotes found</b><GraphLegend /></span></li>
      <li><i>{showSources ? 3 : 2}</i><span><b>The claim</b>What is being checked</span></li>
      <li><i>{showSources ? 4 : 3}</i><span><b>What the agents concluded</b>Select the verdict to see its quotes</span></li>
    </ol>
    <GraphView graph={graph} filters={graphFilters} selected={selected} onSelect={onSelect} />
    {children}
  </section>;
}

export default function App() {
  const [view, setView] = useState<"workflow" | "sample" | "benchmark" | "live" | "cases">(() => new URLSearchParams(window.location.search).get("view") === "cases" ? "cases" : "sample");
  const [benchmarkCase, setBenchmarkCase] = useState(firstBenchmarkCase);
  const [liveEvents, setLiveEvents] = useState<RumorEvent[]>([]);
  const [liveError, setLiveError] = useState("");
  const [focusedAgent, setFocusedAgent] = useState<AgentRole | null>(null);
  const [liveStatus, setLiveStatus] = useState("idle");
  const [starting, setStarting] = useState(false);
  const liveStream = useRef<ReturnType<typeof streamEvents> | null>(null);
  useEffect(() => () => liveStream.current?.close(), []);
  const [input, setInput] = useState("");
  const [claim, setClaim] = useState("");
  const [step, setStep] = useState(0);
  const [cursor, setCursor] = useState(last);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(8);
  const [tab, setTab] = useState<Tab>("report");
  const [selected, setSelected] = useState<Selection>(null);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => setCursor((sequence) => Math.min(last, sequence + 1)), 1000 / speed);
    return () => window.clearInterval(timer);
  }, [playing, speed]);

  const events = useMemo(() => sample.filter((event) => event.sequence <= cursor), [cursor]);
  const shownEvents = view === "live" ? liveEvents : events;
  const graph = useMemo(() => buildGraph(shownEvents), [shownEvents]);
  const report = useMemo(() => deriveReport(shownEvents, graph), [shownEvents, graph]);
  const latest = shownEvents.at(-1);
  const liveFinished = latest?.event_type === "status_changed" && TERMINAL.includes(latest.payload.status);
  const working = starting || (liveStatus !== "idle" && liveStatus !== "closed" && !liveFinished);
  const replaying = playing && cursor < last;
  useEffect(() => {
    if (cursor === last && playing) {
      setPlaying(false);
      setTab("report");
    }
  }, [cursor, playing]);

  const select = (kind: "node" | "edge", id: string) => {
    setSelected({ kind, id });
    setTab("inspector");
  };
  const jump = (sequence: number) => {
    setPlaying(false);
    setCursor(sequence);
    setTab("activity");
  };
  const activeCheckpoint = currentCheckpoint(cursor);
  const startSample = () => {
    setView("sample");
    setCursor(0);
    setSelected(null);
    setTab("activity");
    setPlaying(true);
  };
  const submitClaim = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const normalized = input.trim();
    if (!normalized || working) return;
    setClaim(normalized);
    setStep(0);
    setPlaying(false);
    const match = matchBenchmarkCase(normalized);
    if (match) {
      setBenchmarkCase(match);
      setView("cases");
      return;
    }
    if (!liveEnabled) {
      setView("workflow");
      return;
    }
    setView("live");
    setLiveEvents([]);
    setFocusedAgent(null);
    setLiveError("");
    setLiveStatus("connecting");
    setSelected(null);
    setTab("activity");
    setStarting(true);
    try {
      const { id } = await api.start(normalized);
      if (typeof id !== "string" || !id) throw new Error("The investigation service did not return a run ID.");
      liveStream.current?.close();
      liveStream.current = streamEvents(id, (next) => {
        setLiveEvents((prior) => prior.some((item) => item.sequence === next.sequence) ? prior : [...prior, next]);
        if (next.event_type === "status_changed" && TERMINAL.includes(next.payload.status)) setTab("report");
      }, setLiveStatus);
    } catch (error) {
      setLiveStatus("closed");
      setLiveError(error instanceof Error ? error.message : "The investigation could not be started.");
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="app demo-app">
      <header className="demo-header">
        <h1><span className="brand-mark" aria-hidden="true">✳</span>Rumour Mill</h1>
        <nav className="demo-tabs" aria-label="Project views">
          <a href="../">Overview</a><a href="./" aria-current="page">Interactive Demo</a>
        </nav>
        <form className="rumour-form" onSubmit={submitClaim}>
          <label className="sr-only" htmlFor="rumour">Your rumour</label>
          <div><input id="rumour" value={input} onChange={(event) => setInput(event.target.value)} maxLength={280} required
            placeholder="Enter one factual claim…" />
          <button className="primary" disabled={!input.trim() || working}>{liveEnabled ? (keylessDemo ? "Run demo agents" : "Run investigation") : "Preview workflow"}</button></div>
          {keylessDemo && <div className="example-claims" aria-label="Example rumours">
            <span>Try an example</span>
            {examples.map(({ label, claim: example }) => <button type="button" key={label} disabled={working} onClick={() => setInput(example)}>{label}</button>)}
          </div>}
        </form>
        <nav className="demo-actions" aria-label="Demo actions">
          <button className="primary" disabled={working} onClick={startSample}>Sample run</button>
          <button disabled={working} aria-pressed={view === "cases"} onClick={() => { setPlaying(false); setView("cases"); }}>Explore benchmark cases</button>
          <button disabled={working} aria-pressed={view === "benchmark"} onClick={() => { setPlaying(false); setView(view === "benchmark" ? "sample" : "benchmark"); }}>
            {view === "benchmark" ? "Back to sample" : "Latest benchmark results"}
          </button>
        </nav>
      </header>

      {view === "cases" && <BenchmarkCases selected={benchmarkCase} onSelect={setBenchmarkCase} />}

      {view === "benchmark" && <section className="benchmark-panel" aria-labelledby="benchmark-heading" dangerouslySetInnerHTML={{ __html: benchmarkHtml }} />}

      {view === "workflow" && <section className="workflow-preview" aria-labelledby="workflow-heading">
        <h2 id="workflow-heading">Workflow preview</h2>
        <p>In a live investigation, these agents would work on your claim. This preview performs no search and produces no verdict.</p>
        <blockquote>{claim}</blockquote>
        <div className="workflow-actions">
          <button onClick={() => setStep(step - 1)} disabled={step === 0}>Previous step</button>
          <button onClick={() => setStep(step + 1)} disabled={step === roles.length - 1}>Next step</button>
        </div>
        <ol className="agent-list">
          {roles.map(({ id, task }, index) => <li key={id} aria-current={index === step ? "step" : undefined}>
            <strong>{AGENT_TEXT[id]}</strong><span>{task}</span>
          </li>)}
        </ol>
      </section>}

      {(view === "live" || view === "sample") && <>
        <div className={`banner ${report.status === "completed" ? "good" : liveError || report.status === "failed" ? "bad" : "info"}`} role="status">
          <span className="dot" aria-hidden="true" />
          {liveError || (view === "live" && liveStatus === "reconnecting" ? "Reconnecting…" : report.status ?? "Starting investigation")}
          {report.statusReason && <> · {report.statusReason}</>}
        </div>
        <main className="sample-workspace graph-workspace">
          <EvidenceNetwork graph={graph} selected={selected?.id ?? null} onSelect={select}>
            {view === "sample" && (
            <div className="replay">
              <button onClick={() => {
                if (cursor === last) setCursor(0);
                if (!replaying) setTab("activity");
                setPlaying(!replaying);
              }}>{replaying ? "Pause" : "Play"}</button>
              <input type="range" aria-label="Replay position" min={0} max={last} value={cursor}
                onChange={(event) => { setPlaying(false); setCursor(Number(event.target.value)); }} />
              <span>{cursor}/{last}</span>
              <select aria-label="Replay speed" value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
                {[2, 4, 8, 16].map((rate) => <option value={rate} key={rate}>{rate}×</option>)}
              </select>
              <button onClick={() => { setPlaying(false); setCursor(last); setTab("report"); }}>Verdict</button>
            </div>
            )}
          </EvidenceNetwork>
          <aside>
            <nav aria-label="Investigation details">
              {(["activity", "inspector", "report"] as Tab[]).map(item =>
                <button key={item} className={tab === item ? "active" : ""} aria-pressed={tab === item} onClick={() => setTab(item)}>
                  {item === "activity" ? "Timeline" : item}
                </button>
              )}
            </nav>
            <div className="panel">
              {tab === "report" && <ReportView r={report} onSelect={id => select("node", id)} />}
              {tab === "inspector" && <Inspector graph={graph} selected={selected} events={shownEvents} />}
              {tab === "activity" && (view === "live" ? <>
            <LiveAgentFlow events={liveEvents} focused={focusedAgent} onFocus={(role) => setFocusedAgent(focusedAgent === role ? null : role)} />
            <div className="live-rationales">
              {Object.entries(report.finalPositions).filter(([role]) => !focusedAgent || focusedAgent === role).map(([role, position]) =>
                <article key={role}><h3>{AGENT_TEXT[role] ?? role} position</h3>
                  <p>{position.rationale}</p>
                  {position.evidence_ids.map((id) => <button className="evidence-link" key={id} onClick={() => select("node", id)}>Inspect {id}</button>)}
                </article>)}
              {report.verdict && (!focusedAgent || focusedAgent === "adjudicator") && <article className="live-conclusion">
                <h3>Why this verdict?</h3>
                {report.verdict.qualifications.map((detail) => <p key={detail}>{detail}</p>)}
                <p>{report.verdict.uncertainty}</p>
                <button className="evidence-link" onClick={() => setTab("report")}>See verdict and citations</button>
              </article>}
            </div>
            <details className="live-event-log" open={!liveFinished || Boolean(focusedAgent)}>
              <summary>{focusedAgent ? (AGENT_TEXT[focusedAgent] ?? focusedAgent) + " activity" : "All agent events"}</summary>
              {focusedAgent && <button className="evidence-link" onClick={() => setFocusedAgent(null)}>Show all agents</button>}
              <Timeline events={focusedAgent ? liveEvents.filter((event) => event.agent_id === focusedAgent) : liveEvents} onSelect={(id) => select("node", id)} />
            </details>
              </> : <>
            <ReasoningMap cursor={cursor} onJump={jump} />
            <ol className="reasoning-steps">
              {checkpoints.map(({ sequence, role, title, detail, evidence }, index) => {
                const current = index === activeCheckpoint;
                return <li key={sequence} aria-current={current ? "step" : undefined}>
                  <div className="step-head"><span className="step-role">{role}</span>
                    <button onClick={() => jump(sequence)}>
                      {title}
                    </button>
                  </div>
                  <p>{cursor >= sequence ? detail : "Select this step to see what changed."}</p>
                  {cursor >= sequence && <button className="evidence-link" onClick={() => select("node", evidence)}>Inspect supporting passage</button>}
                </li>;
              })}
            </ol>
                <Timeline events={events} onSelect={id => select("node", id)} />
              </>)}
            </div>
          </aside>
        </main>
      </>}
    </div>
  );
}
