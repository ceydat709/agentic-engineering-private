"""Web adapter (offline): Tavily mapping, extraction, retries, and the
private-address guard. HTTP and DNS are simulated; no key or network needed."""

from __future__ import annotations

import httpx
import pytest

from rumor_mill.retrieval import RetrievalError, SearchResult
from rumor_mill.retrieval.web import MAX_BYTES, BlockedURL, WebRetrieval, check_url

ARTICLE = """<html><head><title>Space agency page</title>
<meta property="article:published_time" content="2021-03-15"></head><body><article>
<h1>The Great Wall from orbit</h1>
<p>The wall is generally not visible to the unaided eye from orbit, because it is narrow and close in color to its surroundings.</p>
<p>Astronauts have photographed it using long camera lenses, which is where the popular belief may come from.</p>
</article></body></html>"""

DNS = {
    "example.org": ["93.184.215.14"],
    "news.example.com": ["93.184.215.15"],
    "evil.example.com": ["127.0.0.1"],
    "mixed.example.com": ["93.184.215.16", "10.0.0.5"],
    "metadata.example.com": ["169.254.169.254"],
    "v6local.example.com": ["::1"],
}


async def fake_resolve(host: str) -> list[str]:
    return DNS.get(host, [])


def make(handler, **kw) -> WebRetrieval:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
    return WebRetrieval(api_key="tvly-test", client=client, resolve=fake_resolve, backoff=0, **kw)


def page_handler(routes: dict[str, httpx.Response]):
    def handler(req: httpx.Request) -> httpx.Response:
        return routes.get(str(req.url), httpx.Response(404))
    return handler


async def test_search_maps_tavily_results_and_sends_key_in_header():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers.get("authorization")
        seen["body"] = req.content
        return httpx.Response(200, json={"results": [
            {"title": "A", "url": "https://example.org/a", "content": "snippet a"},
            {"title": "no url"},
            {"title": "B", "url": "https://news.example.com/b", "content": ""},
        ]})

    web = make(handler)
    results = await web.search("great wall visible")
    assert [r.url for r in results] == ["https://example.org/a", "https://news.example.com/b"]
    assert results[0].result_id != results[1].result_id and results[1].snippet is None
    assert seen["auth"] == "Bearer tvly-test" and b"tvly-test" not in seen["body"]


async def test_open_extracts_text_title_date():
    web = make(page_handler({"https://example.org/a": httpx.Response(200, text=ARTICLE, headers={"content-type": "text/html; charset=utf-8"})}))
    doc = await web.open(SearchResult(result_id="web_1", url="https://example.org/a", title="from search"))
    assert "not visible to the unaided eye" in doc.text
    assert "<p>" not in doc.text
    assert doc.title == "The Great Wall from orbit"
    assert doc.published_at.year == 2021
    assert doc.canonical_url == "https://example.org/a"


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/admin", "http://localhost:8000/api/investigations", "http://10.1.2.3/",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "file:///etc/passwd", "ftp://example.org/x",
    "http://evil.example.com/", "http://mixed.example.com/", "http://metadata.example.com/",
    "http://v6local.example.com/", "http://printer.local/", "http://0.0.0.0/",
])
async def test_blocked_urls(url):
    with pytest.raises(BlockedURL):
        await check_url(url, fake_resolve)


async def test_public_url_allowed():
    await check_url("https://example.org/a", fake_resolve)


async def test_redirect_to_private_address_is_blocked():
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    web = make(handler)
    with pytest.raises(BlockedURL):
        await web.open(SearchResult(result_id="web_1", url="https://example.org/r"))
    assert calls == ["https://example.org/r"]  # never requested the private address


async def test_redirect_to_public_page_is_followed():
    web = make(page_handler({
        "https://example.org/old": httpx.Response(301, headers={"location": "/new"}),
        "https://example.org/new": httpx.Response(200, text=ARTICLE, headers={"content-type": "text/html"}),
    }))
    doc = await web.open(SearchResult(result_id="web_1", url="https://example.org/old"))
    assert doc.url == "https://example.org/new"


async def test_unavailable_and_unreadable_pages_return_none():
    web = make(page_handler({
        "https://example.org/pdf": httpx.Response(200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"}),
        "https://example.org/empty": httpx.Response(200, text="<html><body><script>x()</script></body></html>", headers={"content-type": "text/html"}),
    }))
    for path in ("gone", "pdf", "empty"):
        assert await web.open(SearchResult(result_id="w", url=f"https://example.org/{path}")) is None


async def test_oversized_response_is_refused():
    web = make(lambda req: httpx.Response(200, content=b"x" * (MAX_BYTES + 10), headers={"content-type": "text/plain"}))
    with pytest.raises(RetrievalError):
        await web.open(SearchResult(result_id="w", url="https://example.org/big"))


async def test_retries_transient_errors_then_gives_up():
    n = {"calls": 0}

    def flaky(req):
        n["calls"] += 1
        return httpx.Response(503) if n["calls"] < 3 else httpx.Response(200, json={"results": []})

    assert await make(flaky).search("q") == [] and n["calls"] == 3

    n["calls"] = 0
    with pytest.raises(RetrievalError):
        await make(lambda req: (n.__setitem__("calls", n["calls"] + 1), httpx.Response(503))[1]).search("q")
    assert n["calls"] == 3  # 1 try + 2 retries, no more


async def test_bad_tavily_key_is_a_retrieval_error_not_retried():
    n = {"calls": 0}

    def handler(req):
        n["calls"] += 1
        return httpx.Response(401, json={"detail": "invalid key"})

    with pytest.raises(RetrievalError):
        await make(handler).search("q")
    assert n["calls"] == 1


def test_missing_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        WebRetrieval()


def test_web_adapter_is_live_and_fakes_are_not():
    from rumor_mill.retrieval import FakeRetrieval

    assert WebRetrieval.live is True and FakeRetrieval().live is False


async def test_full_investigation_over_web_adapter():
    from rumor_mill.orchestrator import run_investigation
    from rumor_mill.schemas import InvestigationStatus, RunConfig
    from rumor_mill.store import Store, make_engine
    from tests.fakes import default_llm

    def handler(req):
        if req.url.host == "api.tavily.com":
            return httpx.Response(200, json={"results": [
                {"title": "Space agency page", "url": "https://example.org/a", "content": "not visible"},
                {"title": "Local admin", "url": "http://evil.example.com/", "content": "should be blocked"},
            ]})
        if str(req.url) == "https://example.org/a":
            return httpx.Response(200, text=ARTICLE, headers={"content-type": "text/html"})
        raise AssertionError(f"unexpected request {req.url}")

    store = Store(make_engine("sqlite://"))
    res = await run_investigation("The Great Wall is visible from space.", RunConfig(), make(handler), default_llm(), store)
    assert res.status == InvestigationStatus.COMPLETED
    sources = {e.payload["source"]["url"] for e in store.events(res.investigation_id) if e.event_type == "document_retrieved"}
    assert sources == {"https://example.org/a"}
    assert all(e.eligible for e in store.list_evidence(res.investigation_id))


def test_user_agent_is_configurable(monkeypatch):
    """Wikipedia refuses clients with no contact in the User-Agent (found in
    the first live run, Nov 29); the team sets one without editing code."""
    from rumor_mill.retrieval import web

    monkeypatch.delenv("RUMOR_MILL_USER_AGENT", raising=False)
    assert web.user_agent() == web.DEFAULT_USER_AGENT
    monkeypatch.setenv("RUMOR_MILL_USER_AGENT", "RumorMill/0.1 (https://team.example)")
    w = web.WebRetrieval(api_key="x")
    assert w._client.headers["User-Agent"] == "RumorMill/0.1 (https://team.example)"
