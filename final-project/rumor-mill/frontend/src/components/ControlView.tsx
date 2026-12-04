// Control plane view: submit a claim to both workers (Rumor Mill + a single agent in the
// OpenAI Agents SDK), watch the fan-in gate decide, and resolve escalations by hand.
import { useCallback, useEffect, useState } from "react";
import { control, type ControlJob, type ControlJobDetail, type Ledger } from "../api";
import { LABEL_TEXT } from "../types";

const LABEL: Record<string, string> = LABEL_TEXT;
const LABELS = ["supported", "refuted", "conflicting_evidence", "insufficient_evidence"] as const;
const WORKER_TEXT: Record<string, string> = { rumor_mill: "Rumor Mill (team harness)", agents_sdk: "Single agent (OpenAI Agents SDK)" };
const STATUS_CLASS: Record<string, string> = {
  accepted: "good", resolved: "good", needs_review: "warn", running: "info", queued: "info", failed: "bad", cancelled: "bad",
};

export function ControlView(props: { onOpenInvestigation: (id: string) => void }) {
  const [jobs, setJobs] = useState<ControlJob[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<ControlJobDetail | null>(null);
  const [ledger, setLedger] = useState<Ledger | null>(null);
  const [claim, setClaim] = useState("");
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setJobs(await control.jobs());
      setLedger(await control.ledger());
      if (selected) setDetail(await control.job(selected));
    } catch (e) { setError(String((e as Error).message)); }
  }, [selected]);
  useEffect(() => { refresh(); const t = setInterval(refresh, 2000); return () => clearInterval(t); }, [refresh]);

  const act = async (fn: () => Promise<unknown>) => {
    try { await fn(); await refresh(); } catch (e) { setError(String((e as Error).message)); }
  };
  const openReviews = jobs.filter((j) => j.status === "needs_review").length;

  return (
    <div className="control">
      <form className="claimbar" onSubmit={(e) => {
        e.preventDefault();
        act(async () => { const { id } = await control.submit(claim); setSelected(id); setClaim(""); });
      }}>
        <input aria-label="Claim for the two-worker check" value={claim} onChange={(e) => setClaim(e.target.value)}
          placeholder="Enter one factual claim: both workers check it, the gate verifies, a person decides if they can't agree…" />
        <button type="submit" disabled={claim.trim().length < 3}>Check with both workers</button>
      </form>
      {error && <div className="banner bad" onClick={() => setError(null)}>{error} (click to dismiss)</div>}
      {ledger && (
        <p className="muted">
          Spent ${ledger.spent_usd.toFixed(4)}{ledger.budget_usd != null ? ` of $${ledger.budget_usd.toFixed(2)} budget` : ""}
          {ledger.stopped_reason ? ` · paused: ${ledger.stopped_reason}` : ""} · {openReviews} awaiting human review
        </p>
      )}
      <div className="control-cols">
        <section>
          <h2>Jobs</h2>
          <table className="jobs">
            <thead><tr><th>Status</th><th>Decision</th><th>Claim</th></tr></thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id} onClick={() => setSelected(j.id)} className={j.id === selected ? "active" : ""}>
                  <td><span className={`pill ${STATUS_CLASS[j.status] ?? ""}`}>{j.status.replace("_", " ")}</span></td>
                  <td>{j.decision_label ? LABEL[j.decision_label] ?? j.decision_label : "–"}</td>
                  <td>{j.claim}</td>
                </tr>
              ))}
              {!jobs.length && <tr><td colSpan={3} className="muted">No jobs yet.</td></tr>}
            </tbody>
          </table>
        </section>
        <section>
          {detail ? <JobDetail job={detail} onOpenInvestigation={props.onOpenInvestigation}
            onKill={() => act(() => control.kill(detail.id))} onResume={() => act(() => control.resume(detail.id))}
            onResolve={(label, reviewer, note) => act(() => control.resolve(detail.id, label, reviewer, note))} />
            : <p className="muted">Select a job to see both workers' verdicts and the gate's decision.</p>}
        </section>
      </div>
    </div>
  );
}

function JobDetail(props: {
  job: ControlJobDetail; onOpenInvestigation: (id: string) => void; onKill: () => void; onResume: () => void;
  onResolve: (label: string, reviewer: string, note: string) => void;
}) {
  const { job } = props;
  const [label, setLabel] = useState<string>(LABELS[0]);
  const [reviewer, setReviewer] = useState("");
  const [note, setNote] = useState("");
  return (
    <div className="job-detail">
      <h2>{job.claim}</h2>
      <p><span className={`pill ${STATUS_CLASS[job.status] ?? ""}`}>{job.status.replace("_", " ")}</span>{" "}
        {job.decision_reason && <span className="muted">{job.decision_reason}</span>}</p>
      <div className="row">
        {(job.status === "queued" || job.status === "running") && <button onClick={props.onKill}>Kill</button>}
        {(job.status === "failed" || job.status === "cancelled") && <button onClick={props.onResume}>Resume</button>}
      </div>
      {job.results.map((r) => (
        <div key={r.worker} className={`worker-card worker-${r.worker}`}>
          <h3>{WORKER_TEXT[r.worker] ?? r.worker}: {r.label ? LABEL[r.label] ?? r.label : r.status}</h3>
          {r.error && <p className="bad-text">{r.error}</p>}
          {r.rationale && <p>{r.rationale}</p>}
          {r.flags.length > 0 && <p className="warn-text">Flags: {r.flags.join(", ")}</p>}
          <ul>
            {r.citations.map((c, i) => (
              <li key={i}>“{c.quote}” {c.url ? <a href={c.url.startsWith("http") ? c.url : undefined} target="_blank" rel="noreferrer">{c.title || c.url}</a> : null}</li>
            ))}
          </ul>
          {r.worker === "rumor_mill" && r.trace_ref &&
            <button onClick={() => props.onOpenInvestigation(r.trace_ref!)}>Open the evidence graph</button>}
        </div>
      ))}
      {job.status === "needs_review" && (
        <form className="review" onSubmit={(e) => { e.preventDefault(); props.onResolve(label, reviewer, note); }}>
          <h3>Human review</h3>
          <p className="muted">The gate could not accept this automatically. Read both verdicts and their quotes, then decide.</p>
          <select aria-label="Decision" value={label} onChange={(e) => setLabel(e.target.value)}>
            {LABELS.map((l) => <option key={l} value={l}>{LABEL[l] ?? l}</option>)}
          </select>
          <input aria-label="Reviewer" placeholder="Your name" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          <input aria-label="Note" placeholder="Why (sources you checked)" value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="submit" disabled={!reviewer.trim()}>Record decision</button>
        </form>
      )}
      {job.review?.resolved_at && (
        <p className="muted">Decided by {job.review.reviewer}: {LABEL[job.review.resolved_label ?? ""] ?? job.review.resolved_label}. {job.review.note}</p>
      )}
    </div>
  );
}
