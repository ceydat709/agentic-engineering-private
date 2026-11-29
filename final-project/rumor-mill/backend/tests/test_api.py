"""API (target: fake): REST routes, SSE streaming with resume, graph, report, cancel."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from rumor_mill.api.app import create_app
from rumor_mill.graph import build_graph
from rumor_mill.schemas import RunConfig
from rumor_mill.store import Store, make_engine
from tests.fakes import default_corpus, default_llm

CLAIM = "The Great Wall of China is visible from space with the naked eye."


def make(delay=0.0):
    store = Store(make_engine("sqlite://"))
    app = create_app(store, lambda: default_llm(delay=delay), default_corpus, RunConfig())
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    return store, app, client


async def read_sse(client, url, headers=None) -> list[dict]:
    events = []
    async with client.stream("GET", url, headers=headers or {}) as resp:
        assert resp.status_code == 200
        cur = {}
        async for line in resp.aiter_lines():
            if line.startswith("id:"):
                cur["id"] = int(line[3:].strip())
            elif line.startswith("event:"):
                cur["event"] = line[6:].strip()
            elif line.startswith("data:"):
                cur["data"] = json.loads(line[5:].strip())
            elif line == "" and cur:
                events.append(cur)
                cur = {}
    return events


async def wait_done(client, inv_id):
    for _ in range(500):
        s = (await client.get(f"/api/investigations/{inv_id}")).json()["status"]
        if s != "running":
            return s
        await asyncio.sleep(0.01)
    raise AssertionError("run never finished")


async def test_run_stream_graph_report():
    store, _, client = make()
    async with client:
        inv = (await client.post("/api/investigations", json={"claim": CLAIM})).json()["id"]
        evs = await read_sse(client, f"/api/investigations/{inv}/events")
        assert [e["id"] for e in evs] == list(range(1, len(evs) + 1))
        assert evs[-1]["event"] == "status_changed" and evs[-1]["data"]["payload"]["status"] == "completed"

        resumed = await read_sse(client, f"/api/investigations/{inv}/events", {"Last-Event-ID": "5"})
        assert resumed[0]["id"] == 6 and resumed == evs[5:]

        graph = (await client.get(f"/api/investigations/{inv}/graph")).json()
        assert graph == json.loads(json.dumps(build_graph(store.events(inv)), default=str))
        kinds = {n["type"] for n in graph["nodes"]}
        assert {"claim", "agent", "source", "evidence", "assessment"} <= kinds
        # a source never connects to the claim directly
        assert not any(e["target"] == "claim" and e["source"].startswith("src_") for e in graph["edges"])

        report = (await client.get(f"/api/investigations/{inv}/report")).json()
        assert report["verdict"]["label"] == "refuted"
        assert report["citations"] and all(c["source"]["retrieved_at"] and c["quote"] for c in report["citations"])

        listing = (await client.get("/api/investigations")).json()
        assert listing[0]["id"] == inv and listing[0]["verdict_label"] == "refuted"


async def test_live_stream_while_running_and_conflict():
    store, _, client = make(delay=0.02)
    async with client:
        inv = (await client.post("/api/investigations", json={"claim": CLAIM})).json()["id"]
        second = await client.post("/api/investigations", json={"claim": "another"})
        assert second.status_code == 409
        evs = await read_sse(client, f"/api/investigations/{inv}/events")
        assert [e["id"] for e in evs] == [e.sequence for e in store.events(inv)]


async def test_cancel():
    store, _, client = make(delay=0.05)
    async with client:
        inv = (await client.post("/api/investigations", json={"claim": CLAIM})).json()["id"]
        await asyncio.sleep(0.1)
        r = await client.post(f"/api/investigations/{inv}/cancel")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        assert store.events(inv)[-1].payload["status"] == "cancelled"
        again = await client.post(f"/api/investigations/{inv}/cancel")
        assert again.status_code == 409


async def test_unknown_investigation_is_404():
    _, _, client = make()
    async with client:
        assert (await client.get("/api/investigations/nope")).status_code == 404


@pytest.mark.parametrize("claim", ["", "x" * 2000])
async def test_claim_validation(claim):
    _, _, client = make()
    async with client:
        assert (await client.post("/api/investigations", json={"claim": claim})).status_code == 422
