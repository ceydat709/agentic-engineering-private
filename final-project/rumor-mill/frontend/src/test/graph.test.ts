// Parity: the frontend graph builder must match backend/rumor_mill/graph.py
// on the recorded fixture (regenerate both with `python -m tests.fixtures.make_sample_run`).
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { buildGraph, parseJsonl } from "../graph";

const FIX = resolve(__dirname, "../../../backend/tests/fixtures");
const events = parseJsonl(readFileSync(resolve(FIX, "sample_run.jsonl"), "utf8"));
const backend = JSON.parse(readFileSync(resolve(FIX, "sample_graph.json"), "utf8"));

const byId = <T extends { id: string }>(xs: T[]) => Object.fromEntries(xs.map((x) => [x.id, x]));

describe("graph", () => {
  it("matches the backend graph exactly", () => {
    const g = buildGraph(events);
    expect(byId(g.nodes)).toEqual(byId(backend.nodes));
    expect(byId(g.edges)).toEqual(byId(backend.edges));
  });

  it("never links a source straight to the claim", () => {
    const g = buildGraph(events);
    expect(g.edges.filter((e) => e.target === "claim" && e.source.startsWith("src_"))).toEqual([]);
  });

  it("replaying a prefix gives the graph as it was at that point", () => {
    const k = 20;
    const partial = buildGraph(events.slice(0, k));
    expect(partial.nodes.every((n) => n.sequence <= k)).toBe(true);
    expect(partial.nodes.length).toBeLessThan(buildGraph(events).nodes.length);
  });
});
