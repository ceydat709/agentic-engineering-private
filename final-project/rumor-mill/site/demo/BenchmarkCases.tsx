import data from "./benchmark-cases.json";
import { AGENT_TEXT, LABEL_TEXT } from "./types";

const cases = data as Array<{
  id: string;
  claim: string;
  reference: string;
  rumourMill: string | null;
  singleAgent: string | null;
  sdk: string | null;
  gate: string;
  gateReason: string | null;
  first: Record<string, string>;
  final: Record<string, string>;
  revisions: { agent: string; from: string; to: string; round: number }[];
  citations: { page_id: string; sentence_ids: number[]; stance: string }[];
}>;

const labels: Record<string, string> = {
  ...LABEL_TEXT, SUPPORTS: "Supported", REFUTES: "Refuted", "NOT ENOUGH INFO": "Not enough information",
};
const label = (value: string | null | undefined) => value ? labels[value] ?? value.replaceAll("_", " ") : "No verdict";
const normalize = (claim: string) => claim.trim().toLowerCase().replace(/[.!?]+$/, "");
export const firstBenchmarkCase = cases[0].id;
export const matchBenchmarkCase = (claim: string) => cases.find((item) => normalize(item.claim) === normalize(claim))?.id;

export function BenchmarkCases({ selected, onSelect }: { selected: string; onSelect: (id: string) => void }) {
  const item = cases.find(({ id }) => id === selected) ?? cases[0];
  const roles = Array.from(new Set([...Object.keys(item.first), ...Object.keys(item.final)]));
  return <section className="benchmark-panel benchmark-cases" aria-labelledby="benchmark-cases-title">
    <h2 id="benchmark-cases-title">Recorded benchmark cases</h2>
    <p>These are nine actual runs from the 350-claim FEVER experiment. The benchmark ran the models against a fixed Wikipedia-derived index. This view shows saved positions, outcomes, and citation locations from those runs.</p>
    <label htmlFor="benchmark-case">Choose a benchmark claim</label>
    <select id="benchmark-case" value={item.id} onChange={(event) => onSelect(event.target.value)}>
      {cases.map(({ id, claim }) => <option value={id} key={id}>{claim}</option>)}
    </select>
    <h3>{item.claim}</h3>
    <dl className="case-outcomes">
      {[
        ["FEVER reference", item.reference], ["Rumour Mill", item.rumourMill],
        ["Same-model single agent", item.singleAgent], ["OpenAI Agents SDK", item.sdk],
      ].map(([title, result]) => <div key={title}><dt>{title}</dt><dd>{label(result)}</dd></div>)}
    </dl>
    <figure className="reasoning-map case-flow">
      <figcaption>How Rumour Mill’s positions changed</figcaption>
      <div className="case-positions">
        {roles.map((role) => <div key={role}><strong>{AGENT_TEXT[role] ?? role}</strong><span>{label(item.first[role])}</span><span aria-hidden="true">→</span><span>{label(item.final[role])}</span></div>)}
        {roles.length === 0 && <p>No investigator positions were saved for this run.</p>}
      </div>
      {item.revisions.map(({ agent, from, to, round }, index) => <p key={index}>Round {round}: {AGENT_TEXT[agent] ?? agent} changed from {label(from)} to {label(to)}.</p>)}
      <p><strong>Verification gate:</strong> {label(item.gate)}{item.gateReason && <> · {item.gateReason.replaceAll("_", " ")}</>}</p>
    </figure>
    <h3>Saved citation locations</h3>
    {item.citations.length > 0 ? <ul className="case-citations">
      {item.citations.map(({ page_id, sentence_ids, stance }, index) => <li key={index}>
        <strong>{page_id.replaceAll("_", " ")}</strong> · {stance} · FEVER sentence {sentence_ids.join(", ")}
      </li>)}
    </ul> : <p>No citations were recorded for this verdict.</p>}
    <p><a href="https://github.com/ceydat709/agentic-engineering-private/blob/5e95118/final-project/rumor-mill/plan/7-power-test.md">Experiment design and full results</a> (repository access required)</p>
  </section>;
}
