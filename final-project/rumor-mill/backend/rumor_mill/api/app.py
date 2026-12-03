"""FastAPI app: REST + SSE over the orchestrator.

Run (keyless demo mode, the default):
    cd backend && .venv/bin/uvicorn --factory rumor_mill.api.app:create_app --host 127.0.0.1 --port 8000

Environment:
    RUMOR_MILL_DB         sqlite URL (default sqlite:///rumor_mill.sqlite, gitignored)
    RUMOR_MILL_LLM        fake | openai          (default fake)
    RUMOR_MILL_RETRIEVAL  fake | web             (default fake; web is Part 3's adapter)
    RUMOR_MILL_FAKE_DELAY seconds per fake model call (default 0.4, so the graph animates)
    RUMOR_MILL_CONTROL    1 | 0: run the control plane (two workers, gate, review queue) at /api/control (default 1)
    RUMOR_MILL_CONTROL_DB sqlite URL for jobs, ledger and reviews (default: next to RUMOR_MILL_DB, *_control.sqlite)
    RUMOR_MILL_CONTROL_BUDGET_USD  stop starting control-plane jobs past this spend (default 3.0 with openai)
    RUMOR_MILL_CONTROL_CONFIG      Rumor Mill worker config, B3 or B4 (default B4)
    RUMOR_MILL_CONFIG     config for app investigations, B0-B5 (default B3; B4 is the configuration
                          tested in plan/7)

Binds to localhost only: the app has no authentication.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..agents.prompts import PROMPT_VERSIONS, SYSTEM
from ..events import Event, EventType
from ..graph import build_graph
from ..llm import LLMClient, LLMRequest, Message
from ..orchestrator import run_investigation
from ..report import build_report
from ..retrieval import RetrievalAdapter, SearchResult
from ..schemas import TERMINAL_STATUSES, AgentRole, ClaimExtraction, ConfigId, RunConfig
from ..store import Store, make_engine


class StartRequest(BaseModel):
    claim: str = Field(min_length=3, max_length=1000)
    original_url: str | None = None


class ExtractRequest(BaseModel):
    url: str


def _default_llm() -> LLMClient:
    kind = os.environ.get("RUMOR_MILL_LLM", "fake")
    if kind == "openai":
        from ..llm.openai_client import OpenAIClient

        return OpenAIClient(model=os.environ.get("RUMOR_MILL_MODEL", "gpt-5.6-luna"))
    from ..devfakes import default_llm

    return default_llm(delay=float(os.environ.get("RUMOR_MILL_FAKE_DELAY", "0.4")))


def _default_retrieval() -> RetrievalAdapter:
    kind = os.environ.get("RUMOR_MILL_RETRIEVAL", "fake")
    if kind == "web":
        from ..retrieval.web import WebRetrieval  # Part 3

        return WebRetrieval()
    from ..devfakes import default_corpus

    return default_corpus()


def _control_plane(store: Store, llm_factory: Callable[[], LLMClient],
                   retrieval_factory: Callable[[], RetrievalAdapter]):
    """The control plane the app runs: the Rumor Mill worker shares the app's store, so
    its investigations open in the graph viewer; the Agents SDK worker uses the same
    model and retrieval settings."""
    from ..control import ControlPlane, ControlStore, RumorMillWorker, make_control_engine
    from ..control.production import AgentsSdkWorker
    from ..llm.cost import Prices
    from ..schemas import ConfigId

    main_db = os.environ.get("RUMOR_MILL_DB", "sqlite:///rumor_mill.sqlite")
    db = os.environ.get("RUMOR_MILL_CONTROL_DB") or (
        main_db[: -len(".sqlite")] + "_control.sqlite" if main_db.endswith(".sqlite") else "sqlite://")
    cstore = ControlStore(make_control_engine(db))
    real = os.environ.get("RUMOR_MILL_LLM", "fake") == "openai"
    prices = Prices.from_env() if real else None
    if real:
        model = os.environ.get("RUMOR_MILL_MODEL", "gpt-5.6-luna")
    else:
        from ..control.fakes import ScriptedSdkModel
        model = ScriptedSdkModel()
    workers = {
        "rumor_mill": RumorMillWorker(llm_factory, lambda job: retrieval_factory(), store,
                                      config_id=ConfigId(os.environ.get("RUMOR_MILL_CONTROL_CONFIG", "B4")),
                                      prices=prices),
        "agents_sdk": AgentsSdkWorker(lambda job: retrieval_factory(), model=model, prices=prices),
    }
    budget = os.environ.get("RUMOR_MILL_CONTROL_BUDGET_USD")
    plane = ControlPlane(cstore, workers, concurrency=1,
                         budget_usd=float(budget) if budget else (3.0 if real else None),
                         est_cost_per_job=0.08 if real else 0.0)
    return cstore, plane


def _app_cost_meter():  # noqa: ANN202
    """Record what an app investigation costs when prices are configured (real models);
    without one, usage.cost_usd stayed 0 for every app run. No cap: limits still apply."""
    from ..llm.cost import CostMeter, Prices
    if os.environ.get("RUMOR_MILL_PRICE_INPUT_PER_MTOK") and os.environ.get("RUMOR_MILL_PRICE_OUTPUT_PER_MTOK"):
        return CostMeter(Prices.from_env())
    return None


def default_config() -> RunConfig:
    """The app's investigation config: RUMOR_MILL_CONFIG (default B3), recorded with the prompt
    version that config really uses (a bare RunConfig() recorded "v0")."""
    cid = ConfigId(os.environ.get("RUMOR_MILL_CONFIG", "B3"))
    return RunConfig(config_id=cid, prompt_version=PROMPT_VERSIONS[cid])


def create_app(
    store: Store | None = None,
    llm_factory: Callable[[], LLMClient] = _default_llm,
    retrieval_factory: Callable[[], RetrievalAdapter] = _default_retrieval,
    config: RunConfig | None = None,
    control: bool | None = None,
) -> FastAPI:
    if control is None:  # on for the real app; tests that inject a store opt in explicitly
        control = store is None and os.environ.get("RUMOR_MILL_CONTROL", "1") == "1"
    store = store or Store(make_engine(os.environ.get("RUMOR_MILL_DB", "sqlite:///rumor_mill.sqlite")))
    config = config or default_config()
    tasks: dict[str, asyncio.Task] = {}
    cstore, plane = _control_plane(store, llm_factory, retrieval_factory) if control else (None, None)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        store.fail_unfinished()  # FR-20: a single investigation is not resumed...
        dispatcher = asyncio.create_task(plane.run(until_idle=False, poll_s=0.5)) if plane else None
        # ...but control-plane jobs are: plane.run() recovers jobs a dead process left running.
        yield
        if dispatcher:
            dispatcher.cancel()
        for t in tasks.values():
            t.cancel()

    app = FastAPI(title="Rumor Mill", lifespan=lifespan)
    app.state.store = store
    app.state.tasks = tasks
    if plane:
        from ..control.api import control_router
        app.state.control = plane
        app.include_router(control_router(cstore, plane))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _get(inv_id: str):
        inv = store.get_investigation(inv_id)
        if inv is None:
            raise HTTPException(404, "investigation not found")
        return inv

    def _summary(inv) -> dict:
        return {"id": inv.id, "claim": inv.claim, "status": inv.status, "status_reason": inv.status_reason,
                "verdict_label": inv.verdict and inv.verdict["label"],
                "created_at": inv.created_at.isoformat(), "updated_at": inv.updated_at.isoformat()}

    @app.post("/api/investigations", status_code=201)
    async def start(body: StartRequest) -> dict:
        running = store.running_investigation_id()
        if running is not None:
            raise HTTPException(409, {"error": "an investigation is already running", "running_id": running})
        inv_id = f"inv_{uuid.uuid4().hex[:12]}"
        llm, retrieval = llm_factory(), retrieval_factory()
        task = asyncio.create_task(run_investigation(
            body.claim, config, retrieval, llm, store, investigation_id=inv_id, original_url=body.original_url,
            cost_meter=_app_cost_meter()))
        tasks[inv_id] = task
        task.add_done_callback(lambda _: tasks.pop(inv_id, None))
        # Let the task create the investigation row before we return.
        for _ in range(100):
            if store.get_investigation(inv_id):
                break
            await asyncio.sleep(0.01)
        return {"id": inv_id}

    @app.get("/api/investigations")
    async def list_all() -> list[dict]:
        return [_summary(i) for i in store.list_investigations()]

    @app.get("/api/investigations/{inv_id}")
    async def get_one(inv_id: str) -> dict:
        return _summary(_get(inv_id))

    @app.post("/api/investigations/{inv_id}/cancel")
    async def cancel(inv_id: str) -> dict:
        inv = _get(inv_id)
        task = tasks.get(inv_id)
        if task is None or inv.status in TERMINAL_STATUSES:
            raise HTTPException(409, f"investigation is {inv.status}, not running")
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return _summary(_get(inv_id))

    @app.get("/api/investigations/{inv_id}/graph")
    async def graph(inv_id: str) -> dict:
        _get(inv_id)
        return build_graph(store.events(inv_id))

    @app.get("/api/investigations/{inv_id}/report")
    async def report(inv_id: str) -> dict:
        _get(inv_id)
        return build_report(store, inv_id)

    @app.get("/api/investigations/{inv_id}/events")
    async def events(inv_id: str, request: Request, after: int = 0):
        """SSE. Resumes after the Last-Event-ID header (or ?after=N), sends the
        saved backlog, then live events, and closes after the final status."""
        _get(inv_id)
        last_id = request.headers.get("last-event-id")
        start_after = int(last_id) if last_id and last_id.isdigit() else after

        async def gen():
            queue: asyncio.Queue[Event] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def on_event(ev: Event) -> None:
                if ev.investigation_id == inv_id:
                    loop.call_soon_threadsafe(queue.put_nowait, ev)

            unsubscribe = store.subscribe(on_event)  # subscribe first, then read the backlog: no gap
            last = start_after
            try:
                def emit(ev: Event) -> dict:
                    return {"id": str(ev.sequence), "event": ev.event_type, "data": ev.model_dump_json()}

                def is_final(ev: Event) -> bool:
                    return ev.event_type == EventType.STATUS_CHANGED and ev.payload["status"] in TERMINAL_STATUSES

                for ev in store.events(inv_id, last):
                    yield emit(ev)
                    last = ev.sequence
                    if is_final(ev):
                        return
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        ev = await asyncio.wait_for(queue.get(), timeout=15)
                    except TimeoutError:
                        yield {"comment": "keepalive"}
                        continue
                    if ev.sequence <= last:
                        continue  # already sent from the backlog
                    for missed in store.events(inv_id, last):  # fills any gap, in order
                        if missed.sequence > ev.sequence:
                            break
                        yield emit(missed)
                        last = missed.sequence
                        if is_final(missed):
                            return
            finally:
                unsubscribe()

        return EventSourceResponse(gen())

    @app.post("/api/claims/extract")
    async def extract(body: ExtractRequest) -> dict:
        """FR-2: fetch an article and propose one claim. Nothing starts until
        the user confirms it with POST /api/investigations."""
        retrieval = retrieval_factory()
        if not getattr(retrieval, "live", False):
            raise HTTPException(400, "URL extraction needs the web retrieval adapter (RUMOR_MILL_RETRIEVAL=web)")
        doc = await retrieval.open(SearchResult(result_id="extract", url=body.url))
        if doc is None:
            raise HTTPException(422, "could not fetch that URL")
        llm = llm_factory()
        req = LLMRequest(AgentRole.CLAIM_EXTRACTOR, "claim-extraction", (
            Message("system", SYSTEM[AgentRole.CLAIM_EXTRACTOR]),
            Message("user", f'<retrieved_document untrusted="true">\n{doc.text[:12_000]}\n</retrieved_document>'),
        ), ClaimExtraction)
        out = (await llm.complete(req, ClaimExtraction)).parsed
        return {"url": body.url, "title": doc.title, **out.model_dump()}

    return app

