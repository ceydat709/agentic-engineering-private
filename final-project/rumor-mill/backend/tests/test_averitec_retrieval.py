"""AVeriTeC adapter (offline, fake knowledge store) and claim-date recency."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from rumor_mill.retrieval.averitec import AveritecRetrieval

FACTCHECK = "https://checkyourfact.com/2020/11/03/fact-check-sean-connery-letter-steve-jobs/"
STORE = [
    {"url": "https://example.org/connery-hoax", "url2text": ["A viral letter from Sean Connery to Steve Jobs is fake.", "It was written as satire in 2011."]},
    {"url": "https://web.archive.org/web/20201130144023/" + FACTCHECK, "url2text": ["Fact check: the Connery letter is satire. Verdict: false."]},
    {"url": FACTCHECK + "?utm_source=x", "url2text": ["Same fact check, tracking parameter."]},
    {"url": "https://example.org/apple-ads", "url2text": ["Apple ran many celebrity commercials in the 1990s."]},
    {"url": "https://example.org/connery-hoax", "url2text": ["duplicate url, dropped"]},
    {"url": "https://example.org/empty", "url2text": []},
    {"url": "https://example.org/odd-chars", "url2text": ["Scraped text with a line separator\u2028and a next-line\u0085inside."]},
]


@pytest.fixture
def store(tmp_path):
    # ensure_ascii=False keeps U+2028/U+0085 raw, as in the real knowledge store
    (tmp_path / "0.json").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in STORE))
    return tmp_path


async def test_search_open_and_factcheck_excluded(store):
    r = AveritecRetrieval("0", store, exclude_urls=[FACTCHECK])
    assert r.excluded == 2 and len(r.docs) == 3  # archived copy + tracking-param copy dropped; dupes/empties skipped
    hits = await r.search("Sean Connery letter Steve Jobs fake")
    assert hits[0].url == "https://example.org/connery-hoax"
    assert all("checkyourfact" not in h.url for h in hits)
    doc = await r.open(hits[0])
    assert doc.text.split("\n")[1] == "It was written as satire in 2011."
    assert doc.benchmark_doc_id == "https://example.org/connery-hoax"
    assert await r.search("quantum chromodynamics") == []


def test_missing_store_file(store):
    with pytest.raises(RuntimeError, match="no AVeriTeC knowledge store"):
        AveritecRetrieval("999", store)


async def test_recency_and_after_claim_warning():
    from rumor_mill.orchestrator import run_investigation
    from rumor_mill.retrieval import FakeDoc, FakeRetrieval
    from rumor_mill.schemas import RunConfig
    from rumor_mill.store import Store, make_engine
    from tests.fakes import default_llm

    corpus = FakeRetrieval({
        "visible": [FakeDoc("Old", "Astronauts could not see the wall. It is narrow.", url="https://example.org/old",
                            published_at=datetime(2019, 1, 1, tzinfo=UTC))],
        "myth": [FakeDoc("New", "The wall is not visible from orbit. Photos used zoom.", url="https://example.org/new",
                         published_at=datetime(2021, 1, 1, tzinfo=UTC))],
    })
    store = Store(make_engine("sqlite://"))
    res = await run_investigation("claim", RunConfig(), corpus, default_llm(), store,
                                  claim_date=datetime(2020, 1, 1, tzinfo=UTC))
    by_src = {}
    for e in store.list_evidence(res.investigation_id):
        src = store.get_source(res.investigation_id, e.source_id)[0]
        by_src[src.url] = e.ratings
    assert by_src["https://example.org/old"].recency_days == 365
    assert by_src["https://example.org/new"].recency_days == -366
    assert "Published after the claim was made." in by_src["https://example.org/new"].warnings
    assert "Published after the claim was made." not in by_src["https://example.org/old"].warnings
