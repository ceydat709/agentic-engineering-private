import os
import re
from pathlib import Path

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi import Request
from demo_scenarios import demo_claim, make_llm, make_retrieval
from rumor_mill.agents.prompts import PROMPT_VERSIONS
from rumor_mill.api.app import create_app
from rumor_mill.schemas import ConfigId, Limits, RunConfig
from live_budget import BudgetedOpenAI, BudgetedWeb, CALL_RESERVE, Ledger, MODEL, OPENAI_LIMIT, TAVILY_SEARCH_LIMIT
from starlette.datastructures import MutableHeaders

PUBLIC_ORIGIN = "https://rumour-mill.netlify.app"
EVENT_STREAM = re.compile(r"^/api/investigations/inv_[0-9a-f]{12}/events$")


def create_public_app():
    live = os.environ.get("RUMOUR_MILL_PUBLIC_LIVE") == "1"
    if live:
        volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
        if volume != "/data" or not os.path.ismount(volume):
            raise RuntimeError("Live mode requires the persistent Railway volume at /data.")
        if not (os.environ.get("OPENAI_API_KEY") and os.environ.get("TAVILY_API_KEY")):
            raise RuntimeError("Live mode requires both provider keys.")
        ledger = Ledger(Path(volume) / "demo-budget.sqlite")
        os.environ["RUMOR_MILL_DB"] = "sqlite:////data/investigations.sqlite"
        config = RunConfig(config_id=ConfigId.B4, prompt_version=PROMPT_VERSIONS[ConfigId.B4], model=MODEL, limits=Limits(
            first_pass_searches=3, first_pass_documents=3, debate_rounds=1,
            debate_followup_searches=1, rechecks=0, wall_clock_seconds=120,
            retrieval_cutoff_seconds=75, token_cap=90_000,
        ))
        app = create_app(llm_factory=lambda: BudgetedOpenAI(ledger),
                         retrieval_factory=lambda: BudgetedWeb(ledger), config=config, control=False)
    else:
        os.environ.setdefault("RUMOR_MILL_DB", "sqlite:////tmp/rumour-mill-demo.sqlite")
        app = create_app(llm_factory=make_llm, retrieval_factory=make_retrieval, control=False)

    @app.middleware("http")
    async def select_demo(request: Request, call_next):
        if request.method != "POST" or request.url.path != "/api/investigations":
            return await call_next(request)
        if live:
            if ledger.remaining("openai", OPENAI_LIMIT) < CALL_RESERVE or ledger.remaining("tavily", TAVILY_SEARCH_LIMIT) < 1:
                return JSONResponse({"detail": "The public demo’s live investigation allowance is exhausted."}, status_code=429)
            return await call_next(request)
        try:
            payload = await request.json()
        except ValueError:
            return await call_next(request)
        claim = payload.get("claim", "") if isinstance(payload, dict) else ""
        token = demo_claim.set(claim if isinstance(claim, str) else "")
        try:
            return await call_next(request)
        finally:
            demo_claim.reset(token)

    async def public_routes(scope, receive, send):
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        method, path = scope["method"], scope["path"]
        if method in {"GET", "HEAD"} and path == "/health":
            await JSONResponse({"status": "ok", "mode": "live" if live else "keyless-demo"})(scope, receive, send)
            return
        is_start = method == "POST" and path == "/api/investigations"
        is_stream = method == "GET" and EVENT_STREAM.fullmatch(path)
        if not (is_start or is_stream):
            await JSONResponse({"detail": "Not found"}, status_code=404)(scope, receive, send)
            return

        async def send_uncached(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["cache-control"] = "no-store"
            await send(message)

        await app(scope, receive, send_uncached)

    return CORSMiddleware(
        public_routes, allow_origins=[PUBLIC_ORIGIN], allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )
