"""FEVER adapter (offline, tiny fake dump): index build, search, open, sentence IDs."""

from __future__ import annotations

import json
import zipfile

import pytest

from rumor_mill.retrieval.fever import FeverRetrieval, build_index, detokenize, fts_query, parse_lines

PAGES = [
    {"id": "Great_Wall_of_China", "text": "...", "lines":
        "0\tThe Great Wall of China is a series of fortifications .\tChina\n"
        "1\t\n"
        "2\tIt is not visible to the naked eye from low Earth orbit -LRB- contrary to popular belief -RRB- .\tOrbit"},
    {"id": "Nikolaj_Coster-Waldau", "text": "...", "lines": "0\tNikolaj Coster-Waldau is a Danish actor .\tDenmark"},
    {"id": "Empty_page", "text": "", "lines": ""},
    {"id": "Moon", "text": "...", "lines": "0\tThe Moon is Earth 's only natural satellite .\n1\tIt orbits Earth ."},
]


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    d = tmp_path_factory.mktemp("fever")
    z = d / "wiki-pages.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("wiki-pages/wiki-001.jsonl", "".join(json.dumps(p) + "\n" for p in PAGES[:2]))
        zf.writestr("wiki-pages/wiki-002.jsonl", "".join(json.dumps(p) + "\n" for p in PAGES[2:]))
        zf.writestr("__MACOSX/wiki-pages/._wiki-001.jsonl", b"\x00\x05\x16\x07 resource fork junk")  # as in the real zip
    path = d / "fever.sqlite"
    assert build_index(z, path, log=lambda s: None) == 3  # empty page skipped
    return path


def test_detokenize_and_parse():
    assert detokenize("orbit -LRB- contrary -RRB- , and Earth 's moon .") == "orbit (contrary), and Earth's moon."
    assert parse_lines("0\tA .\n2\tC .\tlink") == ["A.", "", "C."]


def test_fts_query_is_safe():
    assert fts_query('the "wall" OR NEAR(x) -- drop; *') == '"wall" OR "NEAR" OR "x" OR "drop"'  # "OR" dropped as a stopword
    assert fts_query("the of a") is None


async def test_search_ranks_title_and_opens_sentence_per_line(db):
    r = FeverRetrieval(db)
    hits = await r.search("Is the Great Wall of China visible from orbit?")
    assert hits[0].benchmark_doc_id == "Great_Wall_of_China"
    doc = await r.open(hits[0])
    lines = doc.text.split("\n")
    assert lines[0] == "The Great Wall of China is a series of fortifications."
    assert lines[1] == ""
    assert lines[2].startswith("It is not visible to the naked eye from low Earth orbit (contrary")
    assert doc.benchmark_doc_id == "Great_Wall_of_China" and doc.title == "Great Wall of China"


async def test_title_lookup_handles_possessives_and_disambiguation(db):
    r = FeverRetrieval(db)
    assert (await r.search("Great Wall of China's length"))[0].benchmark_doc_id == "Great_Wall_of_China"
    assert (await r.search("Nikolaj Coster-Waldau acts."))[0].benchmark_doc_id == "Nikolaj_Coster-Waldau"


async def test_missing_page_and_empty_query(db):
    r = FeverRetrieval(db)
    from rumor_mill.retrieval import SearchResult
    assert await r.open(SearchResult(result_id="x", benchmark_doc_id="Nope")) is None
    assert await r.search("the of a") == []


def test_missing_index_is_a_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="build it"):
        FeverRetrieval(tmp_path / "nope.sqlite")


async def test_full_investigation_cites_fever_sentence(db, tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from bench import harness
    from rumor_mill.llm import Prices
    from rumor_mill.schemas import AgentRole, ConfigId
    from tests.fakes import agent, default_llm, investigator

    quote = "It is not visible to the naked eye from low Earth orbit (contrary to popular belief)."
    llm = lambda: default_llm(**{r: agent(investigator("Great Wall of China orbit", "refutes", "refuted", quote=quote))  # noqa: E731
                                 for r in (AgentRole.RESEARCH, AgentRole.SKEPTIC, AgentRole.SINGLE)})
    claims = [harness.Claim("c1", "fever", "The Great Wall of China is visible from space.")]
    await harness.run_benchmark(claims, [ConfigId.B0, ConfigId.B3], out_dir=tmp_path, llm_factory=llm,
                                retrieval_factory=lambda c: FeverRetrieval(db), prices=Prices(0, 0),
                                cap_usd=None, split="dev", log=lambda s: None)
    for rec in harness.load_records(tmp_path / "runs.jsonl"):
        assert rec["status"] == "completed"
        assert {(c["page_id"], c["sentence_id"]) for c in rec["citations"]} == {("Great_Wall_of_China", 2)}
