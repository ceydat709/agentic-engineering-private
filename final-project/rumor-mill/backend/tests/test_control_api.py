"""Control plane over HTTP (target: fake): submit a claim to both workers, watch it
reach the gate, and the human escalation path (open review -> a person resolves)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from rumor_mill.api.app import create_app
from rumor_mill.store import Store, make_engine

CLAIM = "The Great Wall of China is visible from space with the naked eye."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RUMOR_MILL_CONTROL_DB", f"sqlite:///{tmp_path}/control.sqlite")
    monkeypatch.setenv("RUMOR_MILL_FAKE_DELAY", "0")
    app = create_app(store=Store(make_engine(f"sqlite:///{tmp_path}/main.sqlite")), control=True)
    with TestClient(app) as c:
        yield c


def wait_for(client, job_id, statuses, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/control/jobs/{job_id}").json()
        if job["status"] in statuses:
            return job
        time.sleep(0.1)
    raise AssertionError(f"job stuck in {job['status']}")


def test_submit_runs_both_workers_and_the_gate_accepts(client):
    jid = client.post("/api/control/jobs", json={"claim": CLAIM}).json()["id"]
    job = wait_for(client, jid, {"accepted", "needs_review"})
    assert job["status"] == "accepted" and job["decision_label"] == "refuted"
    by = {r["worker"]: r for r in job["results"]}
    assert set(by) == {"rumor_mill", "agents_sdk"}
    assert all(r["citations"] and all(c["quote"] and c["url"] for c in r["citations"]) for r in by.values())
    rm_inv = by["rumor_mill"]["trace_ref"]  # the Rumor Mill run opens in the normal graph viewer
    assert client.get(f"/api/investigations/{rm_inv}/graph").json()["nodes"]
    assert client.get("/api/control/ledger").json()["by_worker"]


def test_human_resolves_an_escalated_job(client):
    jid = client.post("/api/control/jobs", json={"claim": CLAIM}).json()["id"]
    wait_for(client, jid, {"accepted"})
    plane = client.app.state.control
    plane.store.set_job(jid, status="needs_review")
    plane.store.open_review(jid, "workers disagree: rumor_mill says refuted, agents_sdk says supported")
    assert [r["job_id"] for r in client.get("/api/control/reviews").json()] == [jid]
    resp = client.post(f"/api/control/reviews/{jid}", json={"label": "refuted", "reviewer": "ceyda", "note": "NASA"})
    assert resp.json()["status"] == "resolved" and resp.json()["decision_label"] == "refuted"
    assert client.get("/api/control/reviews").json() == []
    assert client.post(f"/api/control/reviews/{jid}", json={"label": "refuted", "reviewer": "x"}).status_code == 409
    assert client.post(f"/api/control/reviews/{jid}", json={"label": "maybe", "reviewer": "x"}).status_code == 422


def test_kill_and_resume_over_http(client):
    plane = client.app.state.control
    plane.budget_usd, plane.stopped_reason = 0.0, None  # hold the queue: nothing may start
    plane.est_cost_per_job = 1.0
    jid = client.post("/api/control/jobs", json={"claim": CLAIM}).json()["id"]
    assert client.post(f"/api/control/jobs/{jid}/kill").json()["status"] == "cancelled"
    assert client.post(f"/api/control/jobs/{jid}/resume").json()["status"] == "queued"
    assert client.post(f"/api/control/jobs/{jid}/resume").status_code == 409
    assert client.post("/api/control/jobs", json={"claim": CLAIM, "workers": ["nope"]}).status_code == 400
