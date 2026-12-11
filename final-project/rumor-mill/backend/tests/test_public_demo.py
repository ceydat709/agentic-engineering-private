"""Red-team checks on the public demo (deploy_app.py, live_budget.py). No network or model calls."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import deploy_app
from live_budget import CALL_RESERVE, OPENAI_LIMIT, BudgetedOpenAI, DemoBudgetExhausted, Ledger
from rumor_mill.agents.prompts import PROMPT_VERSIONS
from rumor_mill.schemas import ConfigId


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("RUMOUR_MILL_PUBLIC_LIVE", raising=False)
    monkeypatch.setenv("RUMOR_MILL_DB", f"sqlite:///{tmp_path}/demo.sqlite")
    with TestClient(deploy_app.create_public_app()) as c:
        yield c


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/investigations"), ("GET", "/api/investigations/inv_000000000000/report"),
    ("POST", "/api/investigations/inv_000000000000/cancel"), ("POST", "/api/claims/extract"),
    ("GET", "/api/control/jobs"), ("GET", "/api/control/ledger"), ("GET", "/docs"), ("GET", "/openapi.json"),
    ("GET", "/api/investigations/../control/jobs"), ("DELETE", "/api/investigations"),
])
def test_public_demo_hides_every_other_route(client, method, path):
    assert client.request(method, path).status_code == 404


def test_public_demo_refuses_other_origins(client):
    ask = {"Access-Control-Request-Method": "POST"}
    bad = client.options("/api/investigations", headers={"Origin": "https://evil.example", **ask})
    assert bad.status_code == 400 and "access-control-allow-origin" not in bad.headers
    good = client.options("/api/investigations", headers={"Origin": deploy_app.PUBLIC_ORIGIN, **ask})
    assert good.headers["access-control-allow-origin"] == deploy_app.PUBLIC_ORIGIN


async def test_public_demo_stops_before_calling_the_model_when_its_budget_is_gone(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-real-key")
    ledger = Ledger(tmp_path / "budget.sqlite")
    while ledger.take("openai", CALL_RESERVE, OPENAI_LIMIT):
        pass
    with pytest.raises(DemoBudgetExhausted):
        await BudgetedOpenAI(ledger).complete(None, None)
    # A restart doesn't reset the budget: it lives on disk.
    assert Ledger(tmp_path / "budget.sqlite").remaining("openai", OPENAI_LIMIT) < CALL_RESERVE


def test_public_demo_refuses_to_go_live_without_persistent_budget_storage(monkeypatch):
    monkeypatch.setenv("RUMOUR_MILL_PUBLIC_LIVE", "1")
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    with pytest.raises(RuntimeError, match="persistent"):
        deploy_app.create_public_app()


def test_public_demo_runs_b4_when_live(monkeypatch, tmp_path):
    seen = {}
    for name, value in {"RUMOUR_MILL_PUBLIC_LIVE": "1", "RAILWAY_VOLUME_MOUNT_PATH": "/data",
                        "OPENAI_API_KEY": "not-a-real-key", "TAVILY_API_KEY": "not-a-real-key",
                        "RUMOR_MILL_DB": "restored by monkeypatch"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(deploy_app.os.path, "ismount", lambda path: True)
    monkeypatch.setattr(deploy_app, "Ledger", lambda path: Ledger(tmp_path / "budget.sqlite"))
    monkeypatch.setattr(deploy_app, "create_app", lambda **kw: seen.update(kw) or FastAPI())
    deploy_app.create_public_app()
    assert seen["config"].config_id == "B4" and seen["config"].prompt_version == PROMPT_VERSIONS[ConfigId.B4]
    assert seen["control"] is False
