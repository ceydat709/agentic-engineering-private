"""Benchmark harness and scorer (target: fake): AC-8 leakage, AC-9 regeneration,
AC-10 spend caps, plus resume and scoring rules."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RUMOR_MILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUMOR_MILL))

from bench import harness, scorer  # noqa: E402
from rumor_mill.llm import Prices  # noqa: E402
from rumor_mill.llm.fake import always  # noqa: E402
from rumor_mill.schemas import AgentRole, ConfigId  # noqa: E402
from tests.fakes import default_corpus, default_llm  # noqa: E402

SAMPLES = RUMOR_MILL / "bench" / "samples"
CLAIMS = harness.load_claims(SAMPLES / "example_claims.jsonl")
GOLD = SAMPLES / "example_gold.jsonl"
ALL = [ConfigId.B0, ConfigId.B1, ConfigId.B2, ConfigId.B3]


async def bench(tmp_path, llms=None, configs=ALL, **kw):
    made = llms if llms is not None else []

    def llm_factory():
        llm = default_llm()
        made.append(llm)
        return llm

    defaults = dict(out_dir=tmp_path, llm_factory=llm_factory, retrieval_factory=lambda c: default_corpus(),
                    prices=Prices(0.0, 0.0), cap_usd=None, split="dev", log=lambda s: None)
    defaults.update(kw)
    summary = await harness.run_benchmark(CLAIMS, configs, **defaults)
    return summary, harness.load_records(tmp_path / "runs.jsonl"), made


async def test_every_job_recorded_with_required_fields(tmp_path):
    summary, records, _ = await bench(tmp_path, repeats=2)
    assert summary["finished"] == len(CLAIMS) * 4 * 2 == len(records)
    r = records[0]
    for field in ("model", "prompt_version", "retrieval", "seed", "usage", "latency_seconds", "label",
                  "first_pass_positions", "final_positions", "citations", "status", "split"):
        assert field in r, field
    assert {rec["config_id"] for rec in records} == {"B0", "B1", "B2", "B3"}


# -- AC-8: no answer leakage ------------------------------------------------------


async def test_gold_never_reaches_a_model(tmp_path):
    llms = []
    await bench(tmp_path, llms=llms)
    markers = [json.loads(line)["note"].split()[-1] for line in GOLD.read_text().splitlines()]
    assert all(m.startswith("GOLD-MARKER") for m in markers)
    texts = [c.text() for llm in llms for c in llm.calls]
    assert texts
    for m in markers:
        assert not any(m in t for t in texts)
    gold_labels = {"REFUTES", "SUPPORTS", "NOT ENOUGH INFO"}
    assert not any(lab in t for lab in gold_labels for t in texts)  # benchmark label strings never appear


def test_claims_file_with_gold_fields_is_refused(tmp_path):
    bad = tmp_path / "claims.jsonl"
    bad.write_text('{"claim_id": "x", "dataset": "fever", "claim": "c", "label": "SUPPORTS"}\n')
    with pytest.raises(ValueError, match="gold"):
        harness.load_claims(bad)


async def test_live_retrieval_is_refused(tmp_path):
    with pytest.raises(RuntimeError, match="live"):
        await bench(tmp_path, retrieval_factory=lambda c: _live())


def _live():
    r = default_corpus()
    r.live = True
    return r


def test_harness_and_scorer_split():
    """Only the scorer opens gold; the harness has no way to receive it."""
    src = (RUMOR_MILL / "bench" / "harness.py").read_text()
    assert "gold" not in harness.run_benchmark.__code__.co_varnames
    imports = [line for line in src.splitlines() if line.lstrip().startswith(("import ", "from "))]
    assert not any("scorer" in line for line in imports)  # harness code never imports the scorer


# -- AC-10: spend caps --------------------------------------------------------------


async def test_cap_stops_new_runs_and_spend_stays_under_it(tmp_path):
    # FakeLLM: 100 in + 50 out tokens per call. At $1000/M in, $2000/M out that's $0.20 a call.
    prices = Prices(1000.0, 2000.0)
    summary, records, _ = await bench(tmp_path, prices=prices, cap_usd=3.0, safety_margin_usd=0.2 * 4, concurrency=4)
    spent = sum(r["usage"]["cost_usd"] for r in records)
    assert summary["not_started_cap_reached"] > 0
    assert spent <= 3.0
    assert abs(summary["spent_usd"] - spent) < 1e-9
    # Rerunning with the same cap starts nothing new: earlier spend counts.
    summary2, records2, _ = await bench(tmp_path, prices=prices, cap_usd=3.0, safety_margin_usd=0.8, concurrency=4)
    assert len(records2) == len(records) and summary2["spent_usd"] == summary["spent_usd"]


# -- resume -------------------------------------------------------------------------


async def test_failed_runs_rerun_and_their_cost_still_counts(tmp_path):
    prices = Prices(1000.0, 2000.0)
    broken = lambda: default_llm(**{AgentRole.ADJUDICATOR: always({"bad": 1}),  # noqa: E731
                                    AgentRole.SINGLE: always({"bad": 1})})
    await bench(tmp_path, llm_factory=broken, configs=[ConfigId.B0], prices=prices)
    first = harness.load_records(tmp_path / "runs.jsonl")
    assert all(r["status"] in ("failed", "inconclusive") for r in first)
    # inconclusive is a finished outcome and is kept; nothing reruns for it
    summary, records, _ = await bench(tmp_path, configs=[ConfigId.B0], prices=prices)
    assert len(records) == len(first)

    # A failed (crashed) run does rerun as attempt 2, and attempt 1's cost stays in the total.
    crashed = dict(first[0], status="failed", key="fever:ex-1:B0:1", attempt=1)
    path = tmp_path / "runs.jsonl"
    rows = [r for r in first if r["key"] != "fever:ex-1:B0:1"] + [crashed]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    summary, records, _ = await bench(tmp_path, configs=[ConfigId.B0], prices=prices)
    again = [r for r in records if r["key"] == "fever:ex-1:B0:1"]
    assert [r["attempt"] for r in again] == [1, 2]
    assert summary["spent_usd"] == pytest.approx(sum(r["usage"]["cost_usd"] for r in records))


# -- scorer and AC-9 -----------------------------------------------------------------


async def test_scorer_and_regeneration(tmp_path):
    await bench(tmp_path)
    runs = tmp_path / "runs.jsonl"
    out = tmp_path / "results"
    scorer.main(["--runs", str(runs), "--gold", str(GOLD), "--out", str(out)])
    with pytest.raises(SystemExit) as ok:
        scorer.main(["--runs", str(runs), "--gold", str(GOLD), "--out", str(out), "--check"])
    assert ok.value.code == 0
    (out / "results.md").write_text((out / "results.md").read_text().replace("1.000", "0.999", 1))
    with pytest.raises(SystemExit) as bad:
        scorer.main(["--runs", str(runs), "--gold", str(GOLD), "--out", str(out), "--check"])
    assert bad.value.code != 0


def rec(claim_id, label, cfg="B3", status="completed", dataset="fever", attempt=1, **kw):
    base = dict(key=f"{dataset}:{claim_id}:{cfg}:1", claim_id=claim_id, dataset=dataset, config_id=cfg, attempt=attempt,
                status=status, label=label, citations=[], proposed_citations=0, rejected_citations=0,
                first_pass_positions={}, final_positions={}, latency_seconds=1.0,
                usage={"input_tokens": 10, "output_tokens": 5, "searches": 1, "cost_usd": 0.01})
    base.update(kw)
    return base


def test_scoring_rules():
    gold = [
        {"claim_id": "a", "dataset": "fever", "label": "REFUTES", "evidence": [[["P", 1], ["Q", 2]]]},
        {"claim_id": "b", "dataset": "fever", "label": "NOT ENOUGH INFO"},
        {"claim_id": "c", "dataset": "fever", "label": "SUPPORTS", "evidence": [[["P", 3]]]},
    ]
    runs = [
        rec("a", "refuted", citations=[{"page_id": "P", "sentence_id": 1}, {"page_id": "Q", "sentence_id": 2}],
            first_pass_positions={"research": "refuted", "skeptic": "supported"},
            final_positions={"research": "supported", "skeptic": "refuted"}),
        rec("b", "conflicting_evidence"),  # maps to NOT ENOUGH INFO -> correct
        rec("c", None, status="failed", attempt=1),
        rec("c", None, status="inconclusive", attempt=2),  # no verdict counts as wrong, not dropped
    ]
    row = scorer.score(runs, gold)["rows"][0]
    assert row["n"] == 3 and row["accuracy"] == pytest.approx(2 / 3, abs=1e-4)
    assert row["fever_score"] == pytest.approx(2 / 3, abs=1e-4)  # a has full evidence group; b is NEI
    assert row["label_mapping_applied"] == 1
    assert row["harmful_revisions"] == 1 and row["helpful_revisions"] == 1
    assert row["pre_debate_position_accuracy"] == 0.5 and row["post_debate_position_accuracy"] == 0.5
    assert row["cost_usd_total_incl_failed"] == pytest.approx(0.04)  # both attempts at c count
    assert row["cost_per_accepted_run"] == pytest.approx(0.04 / 2)  # a and b had verdicts


def test_partial_evidence_does_not_earn_fever_score():
    gold = [{"claim_id": "a", "dataset": "fever", "label": "REFUTES", "evidence": [[["P", 1], ["Q", 2]]]}]
    runs = [rec("a", "refuted", citations=[{"page_id": "P", "sentence_id": 1}])]
    row = scorer.score(runs, gold)["rows"][0]
    assert row["accuracy"] == 1.0 and row["fever_score"] == 0.0


def test_missing_gold_is_an_error():
    with pytest.raises(ValueError, match="no gold"):
        scorer.score([rec("zzz", "refuted")], [])


async def test_benchmark_documents_get_page_and_sentence_ids(tmp_path):
    """Adapter contract: one sentence per line -> cited evidence carries (page, sentence)."""
    from rumor_mill.retrieval import Document, SearchResult

    class FakeFever:
        name, live = "fever-fake", False

        async def search(self, query, *, claim_id=None):
            return [SearchResult(result_id="p1", title="Great_Wall_of_China", benchmark_doc_id="Great_Wall_of_China")]

        async def open(self, result):
            lines = ["The Great Wall is a series of fortifications.", "", "It is not visible to the naked eye from orbit."]
            return Document(result_id=result.result_id, text="\n".join(lines), title=result.title,
                            benchmark_doc_id=result.benchmark_doc_id)

    from tests.fakes import agent, investigator
    llm = lambda: default_llm(**{  # noqa: E731
        AgentRole.RESEARCH: agent(investigator("x", "refutes", "refuted", quote="It is not visible to the naked eye from orbit.")),
        AgentRole.SKEPTIC: agent(investigator("x", "refutes", "refuted", quote="It is not visible to the naked eye from orbit.")),
    })
    _, records, _ = await bench(tmp_path, llm_factory=llm, retrieval_factory=lambda c: FakeFever(), configs=[ConfigId.B3])
    cited = records[0]["citations"]
    assert cited and all(c["page_id"] == "Great_Wall_of_China" and c["sentence_id"] == 2 for c in cited)


# --- AVeriTeC evidence score (FR-31) -----------------------------------------

def exact(pred: str, gold: str) -> float:
    """Toy pairwise metric for rule tests: 1 if identical, else 0."""
    return 1.0 if pred.strip() == gold.strip() else 0.0


def test_averitec_score_rules():
    qa = [["Q1", "A1"], ["Q2", "A2"]]
    gold = [{"claim_id": c, "dataset": "averitec", "label": "Refuted", "qa": qa} for c in "abcd"]
    hit = {"query": "Q1", "quote": "A1"}
    runs = [
        rec("a", "refuted", dataset="averitec", citations=[hit]),            # 1 of 2 gold matched: 0.5 > 0.25, counts
        rec("b", "refuted", dataset="averitec", citations=[]),               # right label, no evidence: 0
        rec("c", "supported", dataset="averitec",                            # perfect evidence, wrong label: 0
            citations=[hit, {"query": "Q2", "quote": "A2"}]),
        rec("d", "refuted", dataset="averitec",                              # match is the 11th item: past the cap of 10
            citations=[{"query": "x", "quote": str(i)} for i in range(10)] + [hit]),
    ]
    row = scorer.score(runs, gold, metric=exact)["rows"][0]
    assert row["averitec_score"] == 0.25
    assert row["averitec_qa_meteor"] == pytest.approx((0.5 + 0 + 1.0 + 0) / 4)


def test_averitec_score_needs_score_above_cutoff():
    gold = [{"claim_id": "a", "dataset": "averitec", "label": "Refuted", "qa": [["Q", str(i)] for i in range(4)]}]
    runs = [rec("a", "refuted", dataset="averitec", citations=[{"query": "Q", "quote": "0"}])]  # exactly 0.25
    row = scorer.score(runs, gold, metric=exact)["rows"][0]
    assert row["averitec_qa_meteor"] == 0.25 and row["averitec_score"] == 0.0  # official rule is strictly > 0.25


def test_averitec_without_gold_qa_is_not_scored():
    gold = [{"claim_id": "a", "dataset": "averitec", "label": "Refuted"}]
    row = scorer.score([rec("a", "refuted", dataset="averitec")], gold)["rows"][0]
    assert row["averitec_score"] is None and row["averitec_qa_meteor"] is None


def test_frozen_averitec_gold_has_qa_and_claims_do_not():
    for split in ("dev", "heldout"):
        gold = scorer.load_jsonl(SAMPLES / f"averitec_{split}_gold.jsonl")
        assert gold and all(g["qa"] and all(len(p) == 2 for p in g["qa"]) for g in gold)
        harness.load_claims(SAMPLES / f"averitec_{split}_claims.jsonl")  # raises if gold fields leaked into claims


async def test_citations_record_the_query_that_found_them(tmp_path):
    from tests.fakes import agent, investigator
    llm = lambda: default_llm(**{  # noqa: E731
        AgentRole.RESEARCH: agent(investigator("great wall naked eye orbit", "refutes", "refuted")),
        AgentRole.SKEPTIC: agent(investigator("is the wall visible from space", "refutes", "refuted")),
    })
    _, records, _ = await bench(tmp_path, llm_factory=llm, configs=[ConfigId.B3])
    cited = [c for r in records for c in r["citations"]]
    assert cited and all(c["quote"] for c in cited)
    assert {c["query"] for c in cited} <= {"great wall naked eye orbit", "is the wall visible from space"}
    assert all(c["query"] for c in cited)


def test_meteor_matches_official_scorer_on_identical_evidence():
    """The real metric, as the official scorer calls it. Needs nltk + its data (downloaded on first use)."""
    pytest.importorskip("nltk")
    pytest.importorskip("scipy")
    try:
        metric = scorer.meteor()
        metric("a test", "a test")
    except LookupError:
        pytest.skip("NLTK data not available offline")
    gold = ["Who built the wall? The Ming dynasty.", "Is it visible from orbit? No."]
    assert scorer.hungarian_score(gold, gold, metric) == pytest.approx(1.0, abs=0.01)
    assert scorer.hungarian_score([], gold, metric) == 0.0


# --- Held-out analysis (bench/analyze.py) -------------------------------------

def test_mcnemar_exact_p():
    from bench.analyze import mcnemar_p
    assert mcnemar_p(5, 1) == pytest.approx(0.21875)
    assert mcnemar_p(3, 0) == pytest.approx(0.25)
    assert mcnemar_p(0, 0) == 1.0 and mcnemar_p(2, 2) == 1.0


def test_committed_analysis_regenerates_from_recorded_runs(tmp_path):
    """Like `bench.scorer --check`: analysis.md must be what the recorded runs produce,
    and its accuracy must agree with the scorer's results."""
    from bench import analyze
    res = RUMOR_MILL / "bench" / "results"
    out = tmp_path / "analysis.md"
    analyze.main(["--runs", str(res / "heldout" / "runs.jsonl"), "--gold", str(res / "heldout" / "gold.jsonl"),
                  "--repeats", str(res / "repeats" / "runs.jsonl"), "--out", str(out)])
    assert out.read_text() == (res / "heldout" / "analysis.md").read_text()
    a = json.loads(out.with_suffix(".json").read_text())
    for row in json.loads((res / "heldout" / "results.json").read_text())["rows"]:
        assert a["datasets"][row["dataset"]]["accuracy"][row["config"]] / row["n"] == pytest.approx(row["accuracy"])


def test_adding_a_test_split_never_rewrites_frozen_samples(tmp_path, monkeypatch):
    from bench import make_samples
    monkeypatch.setattr(make_samples, "OUT", tmp_path)
    claims = lambda s: [{"claim_id": s, "dataset": "fever", "claim": s}]  # noqa: E731
    gold = lambda s: [{"claim_id": s, "dataset": "fever", "label": "SUPPORTS"}]  # noqa: E731
    result = {"dev": (claims("d"), gold("d")), "test": (claims("t"), gold("t"))}
    make_samples.write("fever", {"dev": result["dev"]})                      # the frozen split
    make_samples.write("fever", result, only={"test"})                       # adds test, dev unchanged
    assert (tmp_path / "fever_test_claims.jsonl").exists()
    changed = {"dev": (claims("x"), gold("x")), "test": result["test"]}
    with pytest.raises(SystemExit, match="would change"):
        make_samples.write("fever", changed, only={"test"})
    assert "\"d\"" in (tmp_path / "fever_dev_claims.jsonl").read_text()     # frozen file untouched


def test_averitec_question_is_the_agents_question_when_it_recorded_one():
    assert scorer.evidence_question({"note": "Did Biden say it?", "query": "biden quote"}) == "Did Biden say it?"
    assert scorer.evidence_question({"note": "relevant quote", "query": "biden quote"}) == "biden quote"
    assert scorer.evidence_question({"query": "biden quote"}) == "biden quote"
    assert scorer.evidence_question({}) == ""


async def test_b4_runs_record_prompt_v3_and_notes(tmp_path):
    _, records, _ = await bench(tmp_path, configs=[ConfigId.B3, ConfigId.B4])
    versions = {r["config_id"]: r["prompt_version"] for r in records}
    assert versions == {"B3": "v2", "B4": "v3.1"}
    assert all("note" in c for r in records for c in r["citations"])


def test_vote_rules_fixed_before_the_test():
    from bench.analyze import majority
    assert majority(["Refuted", "Supported", "Refuted"], "Supported") == "Refuted"
    assert majority(["Refuted", "Supported", "Conflicting"], "Supported") == "Supported"  # all differ: fallback
    assert majority([None, "Refuted", "Refuted"], None) == "Refuted"                     # a failed repeat is skipped
    assert majority([None, None, "Refuted"], None) is None                              # one vote is no majority
