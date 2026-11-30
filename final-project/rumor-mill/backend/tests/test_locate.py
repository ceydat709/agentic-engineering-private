"""locate() must agree with the hard check: every quote that passes the check
gets a location, and a quote covering several sentences records all of them
(found by Ceyda, Nov 29: these quotes earned no FEVER evidence credit)."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from rumor_mill.checks.hard import find_quote, find_span
from rumor_mill.orchestrator.investigator import locate, spanned_sentences
from rumor_mill.schemas import Source

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bench.scorer import fever_score, predicted_evidence  # noqa: E402

DOC = "\n".join([
    "The Great Wall of China is a series of fortifications.",   # 0
    "It was built across the historical northern borders of ancient Chinese states.",  # 1
    "The wall isn't visible from low Earth orbit  without aid.",  # 2 (double space)
    "Several walls were built from as early as the 7th century BC.",  # 3
])
NOW = datetime(2026, 11, 29, tzinfo=UTC)
ROW = (Source(id="src_1", benchmark_doc_id="Great_Wall_of_China", available=True, content_hash="h", retrieved_at=NOW), DOC)


@pytest.mark.parametrize("quote, sentences", [
    ("It was built across the historical northern borders", [1]),                      # exact
    ("The wall isn’t visible from low Earth orbit without aid.", [2]),                 # curly apostrophe, single space
    ("a series of fortifications. It was built across", [0, 1]),                       # space where the doc has a newline
    ("fortifications.\nIt was built across the historical northern borders of ancient Chinese states.\nThe wall", [0, 1, 2]),
])
def test_quotes_that_pass_the_check_get_every_sentence(quote, sentences):
    assert find_quote(DOC, quote)
    loc = locate(DOC, quote, ROW)
    assert loc.page_id == "Great_Wall_of_China"
    assert loc.sentence_id == sentences[0]
    assert spanned_sentences(DOC, loc) == sentences
    # offsets point at the original text, and cover the quote
    from rumor_mill.checks.hard import normalize
    assert normalize(DOC[loc.char_start:loc.char_end]) == normalize(quote)


def test_quote_ending_at_line_end_does_not_claim_next_sentence():
    loc = locate(DOC, "a series of fortifications.", ROW)
    assert spanned_sentences(DOC, loc) == [0]


def test_fabricated_quote_gets_no_location():
    loc = locate(DOC, "The wall is visible from the Moon.", ROW)
    assert loc.sentence_id is None and loc.char_start is None
    assert find_span(DOC, "The wall is visible from the Moon.") is None


def test_web_source_gets_offsets_but_no_sentence():
    web = (Source(id="src_2", url="https://example.org", available=True, content_hash="h", retrieved_at=NOW), DOC)
    loc = locate(DOC, "fortifications. It was", web)
    assert loc.sentence_id is None and loc.char_start is not None
    assert spanned_sentences(DOC, loc) == []


def test_fever_score_credits_a_two_sentence_quote():
    gold = {"label": "SUPPORTS", "evidence": [[["P", 0], ["P", 1]]]}
    one = {"label": "supported", "citations": [{"page_id": "P", "sentence_id": 0, "sentence_ids": [0, 1]}]}
    assert fever_score(one, gold)
    # records written before sentence_ids existed still score on sentence_id
    old = {"label": "supported", "citations": [{"page_id": "P", "sentence_id": 0}]}
    assert predicted_evidence(old) == [("P", 0)] and not fever_score(old, gold)


def test_spanned_sentences_count_toward_the_five_item_cap():
    gold = {"label": "SUPPORTS", "evidence": [[["P", 9]]]}
    rec = {"label": "supported", "citations": [
        {"page_id": "P", "sentence_id": 0, "sentence_ids": [0, 1, 2]},
        {"page_id": "P", "sentence_id": 3, "sentence_ids": [3, 4]},
        {"page_id": "P", "sentence_id": 9, "sentence_ids": [9]},
    ]}
    assert len(predicted_evidence(rec)) == 6 and not fever_score(rec, gold)
