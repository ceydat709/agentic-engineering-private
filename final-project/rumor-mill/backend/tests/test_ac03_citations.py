"""AC-3 (target: fake): fabricated quotes and unknown evidence IDs never reach
a verdict or the report (FR-14, FR-25, NFR-2)."""

from __future__ import annotations

from rumor_mill.checks import canonical_url, corroboration_counts, find_quote, run_hard_checks
from rumor_mill.events import EventType
from rumor_mill.llm.fake import always
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import (
    AgentRole,
    Evidence,
    EvidenceRatings,
    HardCheckResult,
    InvestigationStatus,
    PassageLocation,
    Rating,
    RunConfig,
    Source,
    Stage,
    Stance,
)
from rumor_mill.store import Store, make_engine
from tests.fakes import adjudicator, agent, default_corpus, default_llm, investigator

FAKE_QUOTE = "NASA confirmed the wall is clearly visible to the naked eye."


async def run(llm):
    store = Store(make_engine("sqlite://"))
    res = await run_investigation("claim", RunConfig(), default_corpus(), llm, store)
    return store, res


def fabricating_skeptic():
    return agent(investigator("great wall myth orbit", "supports", "supported", quote=FAKE_QUOTE))


async def test_fabricated_quote_is_excluded_but_visible():
    store, res = await run(default_llm(**{AgentRole.SKEPTIC: fabricating_skeptic()}))
    evs = {e.quote: e for e in store.list_evidence(res.investigation_id)}
    fake = evs[FAKE_QUOTE]
    assert not fake.eligible and fake.hard_checks.reason == "quote_not_found"
    assert fake.exclusion_reason  # shown with a reason, not hidden
    assert res.status == InvestigationStatus.COMPLETED
    assert fake.id not in res.verdict.citations


async def test_unknown_and_excluded_citations_are_rejected_then_repaired():
    # Adjudicator cites an unknown ID and the fabricated quote on its first try.
    calls = {"n": 0}
    good = adjudicator()

    def adj(req):
        calls["n"] += 1
        out = good(req)
        if calls["n"] == 1:
            out["output"]["verdict"]["citations"] += ["ev_999", "ev_3"]
        return out

    store, res = await run(default_llm(**{AgentRole.SKEPTIC: fabricating_skeptic(), AgentRole.ADJUDICATOR: always(adj)}))
    rejected = {e.payload["evidence_id"]: e.payload["reason"] for e in store.events(res.investigation_id)
                if e.event_type == EventType.CITATION_REJECTED}
    assert rejected["ev_999"] == "unknown_evidence_id"
    assert res.status == InvestigationStatus.COMPLETED
    assert "ev_999" not in res.verdict.citations
    valid = {e.id for e in store.list_evidence(res.investigation_id) if e.eligible}
    assert set(res.verdict.citations) <= valid
    issued = [e for e in store.events(res.investigation_id) if e.event_type == EventType.VERDICT_ISSUED]
    assert len(issued) == 1 and set(issued[0].payload["verdict"]["citations"]) <= valid


async def test_persistently_invalid_citations_end_inconclusive():
    store, res = await run(default_llm(**{AgentRole.ADJUDICATOR: always(adjudicator(extra_citations=("ev_999",)))}))
    assert res.status == InvestigationStatus.INCONCLUSIVE and res.verdict is None
    types = [e.event_type for e in store.events(res.investigation_id)]
    assert EventType.VERDICT_ISSUED not in types


# -- unit checks ---------------------------------------------------------------


def test_quote_match_tolerates_whitespace_and_curly_quotes_only():
    doc = "He said “no”.\n\n  It was   narrow."
    assert find_quote(doc, 'He said "no". It was narrow.')
    assert not find_quote(doc, "He said no. It was narrow.")  # words must match exactly
    assert not find_quote(doc, "")


def test_canonical_url():
    assert canonical_url("http://www.Example.org/a/?utm_source=x&b=2#frag") == "https://example.org/a?b=2"
    assert canonical_url(None) is None


def _src(i, url, h):
    from datetime import UTC, datetime
    return Source(id=f"src_{i}", url=url, canonical_url=canonical_url(url), retrieved_at=datetime.now(UTC), content_hash=h)


def _ev(i, src, quote, stance=Stance.SUPPORTS):
    return Evidence(id=f"ev_{i}", source_id=src, quote=quote, location=PassageLocation(), stance=stance,
                    retrieved_by=AgentRole.RESEARCH, stage=Stage.FIRST_PASS)


def test_duplicates_and_corroboration():
    s1, s2, s3 = _src(1, "https://a.org/x", "h1"), _src(2, "https://mirror.org/x", "h2"), _src(3, "https://c.org", "h3")
    e1 = _ev(1, "src_1", "The wall is visible.")
    r1 = run_hard_checks(e1, s1, "The wall is visible. More.", [])
    assert r1.passed and r1.duplicate_of is None
    e2 = _ev(2, "src_2", "The wall is visible.")  # same sentence on a mirror site
    r2 = run_hard_checks(e2, s2, "Copy: The wall is visible.", [(e1, s1)])
    assert r2.passed and r2.duplicate_of == "ev_1"
    e3 = _ev(3, "src_3", "Independent.")
    unavailable = run_hard_checks(e3, s3, None, [])
    assert not unavailable.passed and unavailable.reason == "source_unavailable"

    for e, r in ((e1, r1), (e2, r2)):
        e.hard_checks, e.eligible, e.ratings = r, True, EvidenceRatings()
    e3.hard_checks = HardCheckResult(quote_found=True, source_available=True, published_at_known=False, passed=True)
    e3.eligible, e3.ratings = True, EvidenceRatings(independence=Rating.HIGH)
    e4 = _ev(4, "src_3", "Low independence.")
    e4.hard_checks, e4.eligible, e4.ratings = e3.hard_checks, True, EvidenceRatings(independence=Rating.LOW)
    counts = corroboration_counts([e1, e2, e3, e4])
    assert counts["ev_1"] == 2  # e1/e2 collapse into one; e3 adds one; e4 rated low adds none
    assert counts["ev_4"] == 3  # an item always counts itself
