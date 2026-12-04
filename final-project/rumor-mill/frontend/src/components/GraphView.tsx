import {
  Background, ControlButton, Controls, MarkerType, Position, ReactFlow, ReactFlowProvider, useReactFlow,
  type Edge, type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useCallback, useEffect, useMemo, useRef } from "react";
import type { Graph, GraphNode } from "../types";
import { AGENT_TEXT, LABEL_TEXT } from "../types";

export interface Filters {
  agents: Set<string>; // agents whose evidence is shown
  stances: Set<string>;
  showExcluded: boolean;
  showSources: boolean;
}

export const AGENT_COLOR: Record<string, string> = {
  research: "#2563eb", skeptic: "#c2410c", source_evaluator: "#7c3aed", adjudicator: "#0f766e",
  single: "#4b5563", orchestrator: "#6b7280",
};
export const STANCE_COLOR: Record<string, string> = { supports: "#15803d", refutes: "#b91c1c", context: "#8a84a0" };
const STANCE_TEXT: Record<string, string> = { supports: "Supports", refutes: "Refutes", context: "Background" };
const CITES_COLOR = "#5741a1";

// The graph tells one story, left to right: the quotes the agents found, the claim they bear on,
// and what each agent and the adjudicator concluded. Where a quote came from is written on its card;
// the source pages get their own column only when "sources" is switched on. Lines from a position
// or the verdict to the quotes it relies on appear only for the card you select.
const WIDTH = { source: 180, evidence: 304, claim: 236, assessment: 226, heading: 304 };
const GAP = { afterSource: 20, afterEvidence: 40, afterClaim: 32 };
const ROW = { source: 92, evidence: 134, context: 114, assessment: 100 };
const HEIGHT: Record<string, number> = { source: 74, evidence: 120, context: 100, claim: 150, assessment: 88, verdict: 112, heading: 30, colhead: 30 };
const VERDICT_HEIGHT = 112;
const GROUP_GAP = 36;
const EVIDENCE_ORDER = ["supports", "refutes", "context", "excluded"];
const GROUP_TEXT: Record<string, string> = {
  supports: "Supports the claim", refutes: "Refutes the claim", context: "Background (neither way)", excluded: "Excluded by checks",
};
// Keep fitted labels at their CSS font size or larger (zoom 1 to 1.2). When the graph is wider than
// the view, the fit keeps the claim and the verdict on screen; when taller, it centres on the claim.
const FIT = { minZoom: 1, maxZoom: 1.2, pad: 20 };

const evidenceGroup = (n: GraphNode) => (n.data.eligible === false ? "excluded" : n.data.stance);
const truncate = (s: string, n: number) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s);
const labelText = (l: string) => LABEL_TEXT[l as keyof typeof LABEL_TEXT] ?? l;

function host(url: string | null | undefined): string | null {
  if (!url) return null;
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return null; }
}

function stageText(d: Record<string, any>): string {
  if (d.round) return `after round ${d.round}`;
  if (d.stage === "first_pass") return "first look";
  return d.stage ? String(d.stage).replaceAll("_", " ") : "";
}

type Context = {
  challenged: Set<string>; verdictCites: Set<string>; revisedFrom: Map<string, string>; sourceOf: Map<string, string>;
};

function nodeLabel(n: GraphNode, ctx: Context) {
  const d = n.data;
  switch (n.type) {
    case "claim":
      return <div className="n-claim" title={d.text}><div className="n-eyebrow">The claim</div><div className="n-claim-text">{d.text}</div></div>;
    case "agent":
      return <div className="n-agent" style={{ borderColor: AGENT_COLOR[d.role] }}>{AGENT_TEXT[d.role] ?? d.role}</div>;
    case "source": {
      const where = host(d.url) ?? d.benchmark_doc_id ?? "source";
      return <div className="n-source" title={`${d.title ?? ""}\n${d.url ?? d.benchmark_doc_id ?? ""}`}>
        <div className="n-domain">{where}</div>
        <div className="n-title">{d.title ?? d.url ?? d.benchmark_doc_id}</div></div>;
    }
    case "evidence": {
      const excluded = d.eligible === false;
      const from = ctx.sourceOf.get(d.source_id);
      return <div className={`n-evidence stance-${d.stance} ${excluded ? "excluded" : ""}`} title={`“${d.quote}”`}>
        {(ctx.verdictCites.has(n.id) || ctx.challenged.has(n.id) || excluded) && <div className="n-chips">
          {ctx.verdictCites.has(n.id) && <span className="chip chip-cited">In verdict</span>}
          {ctx.challenged.has(n.id) && <span className="chip chip-challenged">Challenged</span>}
          {excluded && <span className="chip chip-excluded">Excluded</span>}
        </div>}
        <div className="n-quote">“{truncate(d.quote, 220)}”</div>
        <div className="n-from">
          {from && <span className="n-site">{from}</span>}
          {d.retrieved_by && <span style={{ color: AGENT_COLOR[d.retrieved_by] }}>found by {AGENT_TEXT[d.retrieved_by] ?? d.retrieved_by}</span>}
        </div></div>;
    }
    case "assessment": {
      const prev = ctx.revisedFrom.get(n.id);
      if (d.verdict) {
        return <div className={`n-assessment n-verdict label-${d.label}`}>
          <div className="n-eyebrow">Verdict</div>
          <div className="n-label">{labelText(d.label)}</div>
          <div className="n-was">click to see its quotes</div></div>;
      }
      return <div className={`n-assessment label-${d.label}`} style={{ borderLeftColor: AGENT_COLOR[d.agent] ?? "#94a3b8" }}>
        <div className="n-eyebrow" style={{ color: AGENT_COLOR[d.agent] }}>{AGENT_TEXT[d.agent] ?? d.agent}{stageText(d) ? ` · ${stageText(d)}` : ""}</div>
        <div className="n-label">{labelText(d.label)}</div>
        {prev && <div className="n-was">was {labelText(prev)}</div>}</div>;
    }
  }
}

export function visibleGraph(graph: Graph, f: Filters): Graph {
  const hidden = new Set<string>();
  for (const n of graph.nodes) {
    if (n.type === "evidence") {
      if (!f.agents.has(n.data.retrieved_by) || !f.stances.has(n.data.stance) || (!f.showExcluded && n.data.eligible === false)) {
        hidden.add(n.id);
      }
    }
    if (n.type === "source" && !f.showSources) hidden.add(n.id);
  }
  return {
    nodes: graph.nodes.filter((n) => !hidden.has(n.id)),
    edges: graph.edges.filter((e) => !hidden.has(e.source) && !hidden.has(e.target)),
  };
}

type GraphProps = {
  graph: Graph; filters: Filters; selected: string | null; onSelect: (kind: "node" | "edge", id: string) => void;
};

export function GraphView(props: GraphProps) {
  // Remount (and so re-fit the view) whenever the number of visible nodes
  // changes. Once a run is finished, the user can zoom and pan freely.
  const count = useMemo(() => visibleGraph(props.graph, props.filters).nodes.length, [props.graph, props.filters]);
  return <ReactFlowProvider key={count}><GraphInner {...props} /></ReactFlowProvider>;
}

type Placed = { node: GraphNode | null; id: string; x: number; y: number; width: number; label?: string; kind: string };

function layout(g: Graph): Placed[] {
  const of = (type: GraphNode["type"]) => g.nodes.filter((n) => n.type === type).sort((a, b) => a.sequence - b.sequence);
  const placed: Placed[] = [];
  const sources = of("source");
  const x: Record<string, number> = {};
  x.source = 0;
  x.evidence = sources.length ? WIDTH.source + GAP.afterSource : 0;
  x.claim = x.evidence + WIDTH.evidence + GAP.afterEvidence;
  x.assessment = x.claim + WIDTH.claim + GAP.afterClaim;

  // Quotes, grouped by what they say about the claim, each group under a heading.
  const evidence = of("evidence").sort((a, b) =>
    EVIDENCE_ORDER.indexOf(evidenceGroup(a)) - EVIDENCE_ORDER.indexOf(evidenceGroup(b)) || a.sequence - b.sequence);
  let y = 0;
  let group: string | null = null;
  const evidenceY = new Map<string, number>();
  for (const n of evidence) {
    const gname = evidenceGroup(n);
    if (gname !== group) {
      if (group !== null) y += GROUP_GAP - 20;
      const count = evidence.filter((e) => evidenceGroup(e) === gname).length;
      placed.push({ node: null, id: `heading:${gname}`, kind: "heading", x: x.evidence, y, width: WIDTH.heading,
        label: `${GROUP_TEXT[gname] ?? gname} · ${count}` });
      y += 36;
      group = gname;
    }
    evidenceY.set(n.id, y);
    const compact = gname === "context" || gname === "excluded";
    placed.push({ node: n, id: n.id, kind: compact ? "context" : "evidence", x: x.evidence, y, width: WIDTH.evidence });
    y += compact ? ROW.context : ROW.evidence;
  }
  const mid = Math.max(y, 160) / 2;

  // Sources (only when switched on) follow the order of their first quote, so lines barely cross.
  const firstEvidenceY = new Map<string, number>();
  for (const e of g.edges) {
    if (e.type === "CONTAINS" && evidenceY.has(e.target)) {
      firstEvidenceY.set(e.source, Math.min(firstEvidenceY.get(e.source) ?? Infinity, evidenceY.get(e.target)!));
    }
  }
  sources.sort((a, b) => (firstEvidenceY.get(a.id) ?? Infinity) - (firstEvidenceY.get(b.id) ?? Infinity) || a.sequence - b.sequence);
  const sourceTop = Math.max(0, mid - (sources.length * ROW.source) / 2);
  sources.forEach((n, i) => placed.push({ node: n, id: n.id, kind: "source", x: x.source, y: sourceTop + i * ROW.source, width: WIDTH.source }));

  // The claim sits at the middle of the quotes; the verdict sits level with it.
  const claim = of("claim")[0];
  if (claim) placed.push({ node: claim, id: claim.id, kind: "claim", x: x.claim, y: mid - HEIGHT.claim / 2, width: WIDTH.claim });

  // Positions: the first investigator above the verdict, the second below, each in order.
  const assessments = of("assessment");
  const verdict = assessments.find((n) => n.data.verdict);
  const byAgent = (role: string) => assessments.filter((n) => !n.data.verdict && n.data.agent === role);
  const above = [...byAgent("research"), ...byAgent("single")];
  const below = [...byAgent("skeptic"),
    ...assessments.filter((n) => !n.data.verdict && !["research", "single", "skeptic"].includes(n.data.agent))];
  const verdictY = mid - VERDICT_HEIGHT / 2;
  if (verdict) placed.push({ node: verdict, id: verdict.id, kind: "verdict", x: x.assessment, y: verdictY, width: WIDTH.assessment });
  above.forEach((n, i) => placed.push({ node: n, id: n.id, kind: "assessment", x: x.assessment,
    y: verdictY - (above.length - i) * ROW.assessment - 12, width: WIDTH.assessment }));
  below.forEach((n, i) => placed.push({ node: n, id: n.id, kind: "assessment", x: x.assessment,
    y: verdictY + VERDICT_HEIGHT + 12 + i * ROW.assessment, width: WIDTH.assessment }));

  // A title above each column, numbered like the guide above the graph.
  const columns = [
    ...(sources.length ? [["source", "Sources"]] : []),
    ["evidence", "Quotes found"], ["claim", "The claim"], ["assessment", "What each agent concluded"],
  ] as [keyof typeof WIDTH, string][];
  columns.forEach(([col, title], i) => {
    const inColumn = placed.filter((p) => p.x === x[col] && (p.kind !== "source" || col === "source"));
    if (!inColumn.some((p) => p.node)) return;
    const top = Math.min(...inColumn.map((p) => p.y));
    placed.push({ node: null, id: `colhead:${col}`, kind: "colhead", x: x[col], y: top - 46, width: Math.max(WIDTH[col], 300), label: `${i + 1}|${title}` });
  });
  return placed;
}

function GraphInner(props: GraphProps) {
  const { graph, filters, selected, onSelect } = props;
  const wrapper = useRef<HTMLDivElement>(null);
  const rf = useReactFlow();
  const extent = useRef<{ b: { x: number; y: number; width: number; height: number }; claimY: number | null } | null>(null);
  const fit = useCallback(() => {
    const el = wrapper.current;
    if (!el || !extent.current) return;
    const W = el.clientWidth, H = el.clientHeight;
    const { b, claimY } = extent.current;
    const zoom = Math.min(FIT.maxZoom, Math.max(FIT.minZoom,
      Math.min((W - 2 * FIT.pad) / b.width, (H - 2 * FIT.pad) / b.height)));
    const x = b.width * zoom <= W - 2 * FIT.pad
      ? (W - b.width * zoom) / 2 - b.x * zoom
      : W - FIT.pad - (b.x + b.width) * zoom;
    const centreY = b.height * zoom <= H - 2 * FIT.pad || claimY === null ? b.y + b.height / 2 : claimY;
    rf.setViewport({ x, y: H / 2 - centreY * zoom, zoom });
  }, [rf]);

  const focus = useRef<{ top: number; bottom: number } | null>(null);
  const { nodes, edges } = useMemo(() => {
    const g = visibleGraph(graph, filters);
    const verdict = graph.nodes.find((n) => n.id === "verdict");
    const ctx: Context = {
      challenged: new Set(graph.edges.filter((e) => e.type === "CHALLENGES").map((e) => e.target)),
      verdictCites: new Set<string>(verdict?.data.citations ?? []),
      revisedFrom: new Map(graph.edges.filter((e) => e.type === "REVISES").map((e) =>
        [e.source, graph.nodes.find((n) => n.id === e.target)?.data.label])),
      sourceOf: new Map(graph.nodes.filter((n) => n.type === "source").map((n) =>
        [n.id, host(n.data.url) ?? n.data.title ?? n.data.benchmark_doc_id ?? ""])),
    };

    // What the selection touches: its own lines, and for a position or the verdict, what it cites.
    const drawn = g.edges.filter((e) => e.type === "CONTAINS" || e.type === "SUPPORTS" || e.type === "REFUTES"
      || (e.type === "CITES" && selected !== null && (e.source === selected || e.target === selected)));
    const related = new Set<string>();
    if (selected) {
      related.add(selected);
      for (const e of drawn) if (e.source === selected || e.target === selected) { related.add(e.source); related.add(e.target); }
    }
    // The claim stays solid: it anchors the view, and "cited" lines pass behind it.
    const dim = (id: string) => selected !== null && related.size > 1 && !related.has(id) && id !== "claim";

    const placed = layout(g);
    if (placed.length) {
      const x0 = Math.min(...placed.map((p) => p.x)), y0 = Math.min(...placed.map((p) => p.y));
      // Column titles may run wider than their column; they don't count toward the width to fit.
      const x1 = Math.max(...placed.filter((p) => p.kind !== "colhead").map((p) => p.x + p.width));
      const y1 = Math.max(...placed.map((p) => p.y + (HEIGHT[p.kind] ?? 100)));
      const claim = placed.find((p) => p.kind === "claim");
      extent.current = { b: { x: x0, y: y0, width: x1 - x0, height: y1 - y0 }, claimY: claim ? claim.y + HEIGHT.claim / 2 : null };
    } else {
      extent.current = null;
    }

    const rfNodes: Node[] = placed.map((p) => {
      if (!p.node) {
        const [step, title] = (p.label ?? "").split("|");
        const label = p.kind === "colhead"
          ? <div className="n-colhead"><i>{step}</i>{title}</div>
          : <div className="n-heading">{p.label}</div>;
        return {
          id: p.id, position: { x: p.x, y: p.y }, data: { label },
          className: "rf-heading", selectable: false, draggable: false, connectable: false, focusable: false,
          style: { width: p.width, padding: 0, border: "none", background: "transparent" },
        };
      }
      const n = p.node;
      return {
        id: n.id, position: { x: p.x, y: p.y }, data: { label: nodeLabel(n, ctx) },
        className: `rf-${n.type} ${selected === n.id ? "selected" : ""} ${dim(n.id) ? "dimmed" : ""}`,
        style: { width: p.width, padding: 0, border: "none", background: "transparent" },
        sourcePosition: Position.Right, targetPosition: Position.Left,
        draggable: true, connectable: false,
      };
    });
    const shown = new Set(rfNodes.map((n) => n.id));
    // For the verdict or a position, the span of the quotes it cites, so the view can glide to them.
    const sel = selected ? placed.find((p) => p.id === selected) : undefined;
    const cited = placed.filter((p) => p.node && related.has(p.id) && p.id !== selected && p.node.type === "evidence");
    focus.current = sel?.node?.type === "assessment" && cited.length
      ? { top: Math.min(...cited.map((p) => p.y), sel.y), bottom: Math.max(...cited.map((p) => p.y + (HEIGHT[p.kind] ?? 100)), sel.y + 100) }
      : null;

    const rfEdges: Edge[] = drawn.filter((e) => shown.has(e.source) && shown.has(e.target)).map((e) => {
      const touches = selected !== null && (e.source === selected || e.target === selected);
      const faded = selected !== null && related.size > 1 && !touches;
      if (e.type === "CITES") {
        // Drawn from the quote to the position that cites it, so it runs left to right.
        return {
          id: e.id, source: e.target, target: e.source, animated: true,
          style: { stroke: CITES_COLOR, strokeWidth: 2.5 },
          markerEnd: { type: MarkerType.ArrowClosed, color: CITES_COLOR, width: 16, height: 16 },
        };
      }
      const stroke = e.type === "SUPPORTS" ? STANCE_COLOR.supports : e.type === "REFUTES" ? STANCE_COLOR.refutes : "#c3bbd6";
      return {
        id: e.id, source: e.source, target: e.target,
        style: {
          stroke, strokeWidth: touches ? 3 : e.type === "CONTAINS" ? 1.25 : 2,
          opacity: faded ? 0.12 : e.type === "CONTAINS" ? 0.8 : 0.55,
        },
        markerEnd: e.type === "CONTAINS" ? undefined : { type: MarkerType.ArrowClosed, color: stroke, width: 14, height: 14 },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, filters, selected]);

  useEffect(() => {
    const el = wrapper.current, f = focus.current;
    if (!el || !f) return;
    const { x, zoom } = rf.getViewport();
    const H = el.clientHeight;
    const centre = (f.top + f.bottom) / 2;
    // Centre on what it cites when it all fits; otherwise stay put (the inspector lists every quote).
    if ((f.bottom - f.top) * zoom > H - 40) return;
    rf.setViewport({ x, y: H / 2 - centre * zoom, zoom }, { duration: 450 });
  }, [selected, rf]);

  return (
    <div className="graph" ref={wrapper}>
      <ReactFlow nodes={nodes} edges={edges} minZoom={0.15} proOptions={{ hideAttribution: true }} onInit={fit}
        onNodeClick={(_, n) => { if (!n.id.startsWith("heading:") && !n.id.startsWith("colhead:")) onSelect("node", n.id); }}
        onEdgeClick={(_, e) => onSelect("edge", e.id)}>
        <Background gap={24} color="#ddd6ea" />
        <Controls showInteractive={false} showFitView={false}>
          <ControlButton className="react-flow__controls-fitview" onClick={fit} title="Fit view" aria-label="Fit view">
            <svg viewBox="0 0 32 30" aria-hidden="true"><path d="M3.692 4.63c0-.53.4-.938.939-.938h5.215V0H4.708C2.13 0 0 2.054 0 4.63v5.216h3.692V4.631zM27.354 0h-5.2v3.692h5.17c.53 0 .984.4.984.939v5.215H32V4.631A4.624 4.624 0 0027.354 0zm.954 24.83c0 .532-.4.94-.939.94h-5.215v3.768h5.215c2.577 0 4.631-2.13 4.631-4.707v-5.139h-3.692v5.139zm-23.677.94c-.531 0-.939-.4-.939-.94v-5.138H0v5.139c0 2.577 2.13 4.707 4.708 4.707h5.138V25.77H4.631z" /></svg>
          </ControlButton>
        </Controls>
      </ReactFlow>
      {graph.nodes.length === 0 &&
        <div className="graph-empty">Investigate a claim or play the sample run to see how the evidence connects.</div>}
    </div>
  );
}

/** Colour key for the graph; shown above the graph so it never covers a card. */
export function GraphLegend() {
  return (
    <div className="graph-legend" aria-label="Evidence stance legend">
      {Object.entries(STANCE_COLOR).map(([stance, color]) => (
        <span key={stance}><i style={{ background: color }} />{STANCE_TEXT[stance]}</span>
      ))}
    </div>
  );
}
