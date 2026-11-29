import { Background, Controls, MarkerType, ReactFlow, ReactFlowProvider, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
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
const STANCE_COLOR: Record<string, string> = { supports: "#15803d", refutes: "#b91c1c", context: "#6b7280" };
const EDGE_STYLE: Record<string, { stroke: string; dash?: string; animated?: boolean }> = {
  RETRIEVED: { stroke: "#9ca3af" },
  CONTAINS: { stroke: "#9ca3af" },
  SUPPORTS: { stroke: STANCE_COLOR.supports },
  REFUTES: { stroke: STANCE_COLOR.refutes },
  CITES: { stroke: "#0f766e", dash: "4 3" },
  CHALLENGES: { stroke: "#c2410c", animated: true },
  REVISES: { stroke: "#7c3aed", dash: "2 4" },
  STATES: { stroke: "#d1d5db" },
};

const COLUMN: Record<GraphNode["type"], number> = { agent: 0, source: 1, evidence: 2, claim: 3, assessment: 4 };
const X = [0, 260, 540, 880, 1140];
const ROW = 92;

function nodeLabel(n: GraphNode) {
  const d = n.data;
  switch (n.type) {
    case "claim":
      return <div className="n-claim">{d.text}</div>;
    case "agent":
      return <div className="n-agent" style={{ borderColor: AGENT_COLOR[d.role] }}>{AGENT_TEXT[d.role] ?? d.role}</div>;
    case "source":
      return <div className="n-source"><div className="n-title">{d.title ?? d.url ?? d.benchmark_doc_id}</div>
        <div className="n-sub">{d.url ? new URL(d.url).hostname : d.benchmark_doc_id}</div></div>;
    case "evidence": {
      const warn = d.ratings?.warnings?.length > 0;
      return <div className={`n-evidence ${d.eligible === false ? "excluded" : ""}`}
        style={{ borderLeftColor: STANCE_COLOR[d.stance] }}>
        <div className="n-sub">{n.id} · {d.stance}{warn ? " · ⚠" : ""}{d.eligible === false ? " · excluded" : ""}</div>
        <div className="n-quote">“{truncate(d.quote, 90)}”</div></div>;
    }
    case "assessment":
      return <div className={`n-assessment ${d.verdict ? "verdict" : ""}`}
        style={{ borderColor: AGENT_COLOR[d.agent] ?? "#999" }}>
        <div className="n-sub">{d.verdict ? "Verdict" : `${AGENT_TEXT[d.agent] ?? d.agent}${d.round ? ` · round ${d.round}` : ""}`}</div>
        <div className="n-title">{LABEL_TEXT[d.label as keyof typeof LABEL_TEXT] ?? d.label}</div></div>;
  }
}

const truncate = (s: string, n: number) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s);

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
  // changes: new nodes always land on screen, and once a run is finished the
  // user's own zoom and pan are left alone.
  const count = useMemo(() => visibleGraph(props.graph, props.filters).nodes.length, [props.graph, props.filters]);
  return <ReactFlowProvider key={count}><GraphInner {...props} /></ReactFlowProvider>;
}

function GraphInner(props: GraphProps) {
  const { graph, filters, selected, onSelect } = props;
  const { nodes, edges } = useMemo(() => {
    const g = visibleGraph(graph, filters);
    const rows = [0, 0, 0, 0, 0];
    const counts = [0, 0, 0, 0, 0];
    for (const n of g.nodes) counts[COLUMN[n.type]]++;
    const tallest = Math.max(...counts, 1);
    const sorted = [...g.nodes].sort((a, b) => a.sequence - b.sequence);
    const rfNodes: Node[] = sorted.map((n) => {
      const col = COLUMN[n.type];
      const offset = ((tallest - counts[col]) * ROW) / 2; // centre short columns
      const y = offset + rows[col]++ * ROW;
      return {
        id: n.id, position: { x: X[col], y }, data: { label: nodeLabel(n) },
        className: `rf-${n.type} ${selected === n.id ? "selected" : ""}`,
        style: { width: n.type === "claim" ? 220 : 200, padding: 0, border: "none", background: "transparent" },
        draggable: true, connectable: false,
      };
    });
    const rfEdges: Edge[] = g.edges.map((e) => {
      const s = EDGE_STYLE[e.type];
      return {
        id: e.id, source: e.source, target: e.target, animated: !!s.animated,
        label: ["SUPPORTS", "REFUTES", "CHALLENGES", "REVISES"].includes(e.type) ? e.type.toLowerCase() : undefined,
        labelStyle: { fontSize: 10, fill: s.stroke },
        style: { stroke: s.stroke, strokeDasharray: s.dash, strokeWidth: selected === e.id ? 3 : 1.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: s.stroke, width: 14, height: 14 },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, filters, selected]);

  return (
    <div className="graph">
      <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.08, maxZoom: 1.2 }} minZoom={0.15} proOptions={{ hideAttribution: true }}
        onNodeClick={(_, n) => onSelect("node", n.id)} onEdgeClick={(_, e) => onSelect("edge", e.id)}>
        <Background gap={24} />
        <Controls showInteractive={false} />
      </ReactFlow>
      {graph.nodes.length === 0 && <div className="graph-empty">Submit a claim to start an investigation.</div>}
    </div>
  );
}
