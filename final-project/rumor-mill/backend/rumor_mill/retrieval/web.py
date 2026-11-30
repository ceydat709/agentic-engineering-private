"""Live web retrieval for app runs: Tavily search + Trafilatura extraction.

Never used in benchmark runs (FR-28): it is the only adapter with live=True,
and the harness refuses live adapters.

Security (NFR-3, design "Cross-cutting concerns"):
- Only HTTP(S) GET. Redirects are followed by hand, at most MAX_REDIRECTS,
  and every hop is checked again.
- Hosts that resolve to loopback, private, link-local, reserved, multicast,
  or unspecified addresses are refused, so a retrieved link can't reach
  services on the user's machine or network (e.g. 127.0.0.1, 169.254.169.254).
- Responses are capped at MAX_BYTES; only HTML and plain text are read.
Known limit: the address is checked at resolve time, and httpx resolves again
when connecting, so a DNS-rebinding host could still slip through. Acceptable
for a localhost demo app; noted here so nobody assumes otherwise.

Reads TAVILY_API_KEY from the environment.
"""

from __future__ import annotations

import asyncio
import ipaddress
import itertools
import os
import socket
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import httpx

from ..checks import canonical_url
from .base import Document, RetrievalError, SearchResult

TAVILY_URL = "https://api.tavily.com/search"
MAX_REDIRECTS = 5
MAX_BYTES = 3_000_000
READ_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
# Some sites (Wikipedia, per https://w.wiki/4wJS) refuse clients whose
# User-Agent has no contact URL or email. Set RUMOR_MILL_USER_AGENT to
# "RumorMill/0.1 (<team contact URL or email>)" to be let in; the default
# carries no contact so nothing personal is sent unless the team chooses to.
DEFAULT_USER_AGENT = "RumorMill/0.1 (course project fact-checker)"


def user_agent() -> str:
    return os.environ.get("RUMOR_MILL_USER_AGENT") or DEFAULT_USER_AGENT

Resolver = Callable[[str], Awaitable[list[str]]]


class BlockedURL(RetrievalError):
    """The URL is not allowed (scheme, or resolves to a non-public address)."""


async def _system_resolve(host: str) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})


def _is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)


async def check_url(url: str, resolve: Resolver = _system_resolve) -> None:
    """Raise BlockedURL unless url is http(s) to a host with only public addresses."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise BlockedURL(f"scheme not allowed: {parts.scheme or '(none)'}")
    host = parts.hostname
    if not host:
        raise BlockedURL("no host")
    if host.lower() in ("localhost",) or host.lower().endswith((".localhost", ".local", ".internal")):
        raise BlockedURL(f"host not allowed: {host}")
    try:
        addrs = [host] if _looks_like_ip(host) else await resolve(host)
    except (OSError, socket.gaierror) as e:
        raise RetrievalError(f"could not resolve {host}: {e}") from e
    if not addrs:
        raise RetrievalError(f"could not resolve {host}")
    bad = [a for a in addrs if not _is_public(a)]
    if bad:
        raise BlockedURL(f"{host} resolves to a non-public address")


def _looks_like_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _parse_date(value: str | None) -> datetime | None:
    """Trafilatura returns ISO dates ("2021-03-15"); anything else is treated as unknown."""
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def extract(html: str, url: str | None = None) -> tuple[str, str | None, datetime | None]:
    """Main text, title, and publication date from HTML. Empty text if nothing useful."""
    import trafilatura

    d = trafilatura.bare_extraction(html, url=url, with_metadata=True, include_comments=False, include_tables=True)
    if d is None:
        return "", None, None
    d = d if isinstance(d, dict) else d.as_dict()
    return (d.get("text") or "").strip(), d.get("title"), _parse_date(d.get("date"))


class WebRetrieval:
    name = "web"
    live = True

    def __init__(
        self,
        api_key: str | None = None,
        *,
        max_results: int = 5,
        client: httpx.AsyncClient | None = None,
        resolve: Resolver = _system_resolve,
        retries: int = 2,
        backoff: float = 0.5,
    ) -> None:
        self.api_key = api_key or os.environ.get("TAVILY_API_KEY")
        if not self.api_key:
            raise RuntimeError("Set TAVILY_API_KEY to use live web retrieval")
        self.max_results = max_results
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=False,
            headers={"User-Agent": user_agent()},
        )
        self._resolve = resolve
        self._retries = retries
        self._backoff = backoff
        self._ids = itertools.count(1)
        self.queries: list[str] = []

    async def _with_retries(self, fn: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
        """Retry transport errors and 429/5xx, up to `retries` times, with backoff.
        Reads only, so retrying can't repeat a side effect."""
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                resp = await fn()
                if resp.status_code == 429 or resp.status_code >= 500:
                    last = RetrievalError(f"HTTP {resp.status_code}")
                else:
                    return resp
            except httpx.TransportError as e:
                last = e
            if attempt < self._retries:
                await asyncio.sleep(self._backoff * 2**attempt)
        raise RetrievalError(f"request failed after {self._retries + 1} attempts: {last}")

    async def search(self, query: str, *, claim_id: str | None = None) -> list[SearchResult]:
        self.queries.append(query)
        resp = await self._with_retries(lambda: self._client.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"query": query, "max_results": self.max_results, "search_depth": "basic",
                  "include_answer": False, "include_raw_content": False},
        ))
        if resp.status_code != 200:
            raise RetrievalError(f"Tavily returned HTTP {resp.status_code}")
        out = []
        for r in resp.json().get("results", []):
            url = r.get("url")
            if not url:
                continue
            out.append(SearchResult(
                result_id=f"web_{next(self._ids)}", title=r.get("title"), url=url,
                snippet=(r.get("content") or "")[:300] or None,
            ))
        return out

    async def _fetch(self, url: str) -> tuple[str, httpx.Response] | None:
        for _ in range(MAX_REDIRECTS + 1):
            await check_url(url, self._resolve)

            async def get(u: str = url) -> httpx.Response:
                req = self._client.build_request("GET", u)
                resp = await self._client.send(req, stream=True)
                body = b""
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        await resp.aclose()
                        raise RetrievalError(f"response larger than {MAX_BYTES} bytes")
                resp._content = body  # noqa: SLF001 - keep the capped body
                await resp.aclose()
                return resp

            resp = await self._with_retries(get)
            if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                url = urljoin(url, resp.headers["location"])
                continue
            return url, resp
        raise RetrievalError(f"more than {MAX_REDIRECTS} redirects")

    async def open(self, result: SearchResult) -> Document | None:
        if not result.url:
            return None
        fetched = await self._fetch(result.url)
        if fetched is None:
            return None
        final_url, resp = fetched
        if resp.status_code in (401, 403, 404, 410, 451):
            return None  # unavailable: the source is shown as such, its evidence can't be cited
        if resp.status_code != 200:
            raise RetrievalError(f"HTTP {resp.status_code} for {final_url}")
        ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype and ctype not in READ_TYPES:
            return None  # PDFs, images, etc. are out of scope for now
        raw = resp.text
        if ctype == "text/plain":
            text, title, date = raw.strip(), result.title, None
        else:
            text, title, date = extract(raw, final_url)
        if len(text) < 50:
            return None  # nothing extractable (paywall, script-only page)
        return Document(
            result_id=result.result_id, text=text, title=title or result.title, url=final_url,
            canonical_url=canonical_url(final_url), published_at=date,
        )

    async def aclose(self) -> None:
        await self._client.aclose()
