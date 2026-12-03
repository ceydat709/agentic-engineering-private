"""Control-plane evaluation (target: fake): replayed Rumor Mill runs are re-verified
by the gate against re-opened documents, and the scoring (accuracy alone vs gated,
escalations, Rumor Mill fallback, pass^k) is computed from the control plane's records."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

RUMOR_MILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUMOR_MILL))

from bench import control_eval  # noqa: E402
from rumor_mill.control import ControlPlane, ControlStore, make_control_engine  # noqa: E402
from rumor_mill.control.fakes import ScriptedWorker  # noqa: E402
from rumor_mill.retrieval.base import Document  # noqa: E402

DOCS = {"PageA": "Paris is the capital of France. It is large.", "PageB": "The moon orbits Earth."}


class Stub:
    async def open(self, result):
        text = DOCS.get(result.benchmark_doc_id)
        return text and Document(result_id=result.result_id, text=text, benchmark_doc_id=result.benchmark_doc_id)


def rec(cid, label, repeat=1, quote="Paris is the capital of France.", page="PageA"):
    return {"key": f"fever:{cid}:B4:{repeat}", "claim_id": cid, "config_id": "B4", "repeat": repeat, "label": label,
            "investigation_id": f"inv{cid}{repeat}", "usage": {"input_tokens": 1, "output_tokens": 1, "cost_usd": 0.02},
            "citations": [{"page_id": page, "quote": quote}] if label else []}


def run(tmp_path, records, sdk_labels, repeats=1):
    store = ControlStore(make_control_engine(f"sqlite:///{tmp_path}/c.sqlite"))

    class Sdk(ScriptedWorker):  # answers per claim and repeat; no shared state between concurrent jobs
        async def run(self, job, save):
            label = sdk_labels[job["claim_id"]][int(job["id"].rsplit(":r", 1)[1]) - 1]
            return await ScriptedWorker(self.kind, label).run(job, save)

    plane = ControlPlane(store, {"rumor_mill": control_eval.ReplayWorker(records, "B4", lambda job: Stub()),
                                 "agents_sdk": Sdk("agents_sdk")}, heartbeat_s=0.05)
    for r in range(1, repeats + 1):
        for cid in sdk_labels:
            plane.submit(f"claim {cid}", claim_id=cid, dataset="fever", job_id=f"fever:{cid}:r{r}")
    asyncio.run(plane.run(poll_s=0.01))
    return store


def test_scoring_alone_vs_gated(tmp_path):
    records = [rec("1", "supported"), rec("2", "supported"), rec("3", "refuted"),
               rec("4", "supported", quote="Paris is the capital of Spain.")]  # 4: fabricated quote
    store = run(tmp_path, records, {"1": ["supported"], "2": ["refuted"], "3": ["refuted"], "4": ["supported"]})
    gold = {"1": "SUPPORTS", "2": "SUPPORTS", "3": "SUPPORTS", "4": "SUPPORTS"}
    r = control_eval.score(store, "fever", gold, {"a": 0.02})
    assert r["n_claims"] == 4 and r["rumor_mill_correct"] == 3
    assert r["accepted"] == 2 and r["accepted_correct"] == 1        # 1 (right) and 3 (both wrong) accepted
    assert r["escalated"] == 2                                       # 2 disagree, 4 fails verification
    assert r["escalation_reasons"] == {"workers disagree": 1, "failed verification": 1}
    assert r["fallback_correct"] == 3
    md = control_eval.to_markdown("fever", r)
    assert "Control plane, auto-accepted" in md and "1/2" in md


def test_pass_k_over_repeats(tmp_path):
    records = [rec("1", "supported", 1), rec("1", "supported", 2), rec("1", "refuted", 3),
               rec("2", "supported", 1), rec("2", "supported", 2), rec("2", "supported", 3)]
    store = run(tmp_path, records, {"1": ["supported"] * 3, "2": ["supported", "supported", "refuted"]}, repeats=3)
    r = control_eval.score(store, "fever", {"1": "SUPPORTS", "2": "SUPPORTS"}, {})
    rel = r["reliability"]
    assert rel["k"] == 3 and rel["claims"] == 2
    assert rel["rumor_mill"]["pass^3"] == 0.5 and rel["agents_sdk"]["pass^3"] == 0.5
    assert rel["control_plane_auto"]["pass^3"] == 0.0 and rel["control_plane_auto"]["pass^1"] == round(4 / 6, 4)
    # each claim's third run escalates (workers disagree): never wrong on its own, but not the same decision
    assert rel["control_plane_safe"]["pass^3"] == 1.0 and rel["control_plane_safe"]["same_answer_all_runs"] == 0.0
    assert rel["escalation_reasons_all_runs"] == {"workers disagree": 2} and r["escalation_reasons"] == {}
    assert "pass^3" in control_eval.to_markdown("fever", r)


def test_replay_skips_missing_documents_so_the_gate_escalates(tmp_path):
    store = run(tmp_path, [rec("1", "supported", page="Gone")], {"1": ["supported"]})
    [job] = store.list_jobs()
    assert job["status"] == "needs_review" and "without citations" in job["decision_reason"]


def test_results_regenerate_from_the_exported_rows(tmp_path):
    store = run(tmp_path, [rec("1", "supported"), rec("2", "refuted")], {"1": ["supported"], "2": ["supported"]})
    gold = {"1": "SUPPORTS", "2": "REFUTES"}
    rows = control_eval.export_rows(store, "fever")
    assert control_eval.score(rows, "fever", gold, {}) == control_eval.score(store, "fever", gold, {})
    assert {r["job_id"] for r in rows} == {"fever:1:r1", "fever:2:r1"} and all("workers" in r for r in rows)
