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
const X = [0, 210, 440, 740, 980];
const ROW = 100;
const GROUP_GAP = 24;
const EVIDENCE_ORDER = ["supports", "refutes", "context", "excluded"];
// Keep fitted labels at their CSS font size or larger. Pan to reach nodes
// outside the viewport, or use the zoom controls for an overview.
const FIT_VIEW_OPTIONS = { padding: 0.08, minZoom: 1, maxZoom: 1.2 };

function evidenceGroup(n: GraphNode) {
  return EVIDENCE_ORDER.indexOf(n.data.eligible === false ? "excluded" : n.data.stance);
}

function nodeLabel(n: GraphNode) {
  const d = n.data;
  switch (n.type) {
    case "claim":
      return <div className="n-claim">{truncate(d.text, 120)}</div>;
    case "agent":
      return <div className="n-agent" style={{ borderColor: AGENT_COLOR[d.role] }}>{AGENT_TEXT[d.role] ?? d.role}</div>;
    case "source":
      return <div className="n-source"><div className="n-title">{d.title ?? d.url ?? d.benchmark_doc_id}</div>
        <div className="n-sub">{d.url ?? d.benchmark_doc_id}</div></div>;
    case "evidence": {
      const warn = d.ratings?.warnings?.length > 0;
      return <div className={`n-evidence ${d.eligible === false ? "excluded" : ""}`}
        style={{ borderLeftColor: STANCE_COLOR[d.stance] }}>
        <div className="n-sub">{n.id} · {d.stance}{warn ? " · flagged" : ""}{d.eligible === false ? " · excluded" : ""}</div>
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
  // changes. Once a run is finished, the user can zoom and pan freely.
  const count = useMemo(() => visibleGraph(props.graph, props.filters).nodes.length, [props.graph, props.filters]);
  return <ReactFlowProvider key={count}><GraphInner {...props} /></ReactFlowProvider>;
}

function GraphInner(props: GraphProps) {
  const { graph, filters, selected, onSelect } = props;
  const { nodes, edges } = useMemo(() => {
    const g = visibleGraph(graph, filters);
    const columns = X.map((_, column) => g.nodes.filter((n) => COLUMN[n.type] === column)
      .sort((a, b) => (a.type === "evidence" ? evidenceGroup(a) - evidenceGroup(b) : 0) || a.sequence - b.sequence));
    const layouts = columns.map((column) => {
      let y = 0;
      return column.map((node, index) => {
        if (node.type === "evidence" && index > 0 && evidenceGroup(node) !== evidenceGroup(column[index - 1])) {
          y += GROUP_GAP;
        }
        const position = y;
        y += ROW;
        return { node, y: position };
      });
    });
    const tallest = Math.max(0, ...layouts.map((column) => column.at(-1)?.y ?? 0));
    const rfNodes: Node[] = layouts.flatMap((column, col) => column.map(({ node: n, y }) => {
      const offset = (tallest - (column.at(-1)?.y ?? 0)) / 2;
      return {
        id: n.id, position: { x: X[col], y: y + offset }, data: { label: nodeLabel(n) },
        className: `rf-${n.type} ${selected === n.id ? "selected" : ""}`,
        style: { width: n.type === "evidence" ? 240 : 174, padding: 0, border: "none", background: "transparent" },
        draggable: true, connectable: false,
      };
    }));
    const rfEdges: Edge[] = g.edges.map((e) => {
      const s = EDGE_STYLE[e.type];
      return {
        id: e.id, source: e.source, target: e.target, animated: !!s.animated,
        label: ["SUPPORTS", "REFUTES", "CHALLENGES", "REVISES"].includes(e.type) ? e.type.toLowerCase() : undefined,
        labelStyle: { fontSize: 12, fill: s.stroke },
        style: { stroke: s.stroke, strokeDasharray: s.dash, strokeWidth: selected === e.id ? 3 : 1.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: s.stroke, width: 14, height: 14 },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, filters, selected]);

  return (
    <div className="graph">
      <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={FIT_VIEW_OPTIONS} minZoom={0.15} proOptions={{ hideAttribution: true }}
        onNodeClick={(_, n) => onSelect("node", n.id)} onEdgeClick={(_, e) => onSelect("edge", e.id)}>
        <Background gap={24} />
        <Controls showInteractive={false} fitViewOptions={FIT_VIEW_OPTIONS} />
      </ReactFlow>
      {graph.nodes.length === 0
        ? <div className="graph-empty">Investigate a claim or play the sample run to see how the evidence connects.</div>
        : <div className="graph-legend" aria-label="Evidence stance legend">
            {Object.entries(STANCE_COLOR).map(([stance, color]) => (
              <span key={stance}><i style={{ background: color }} />{stance}</span>
            ))}
          </div>}
    </div>
  );
}
