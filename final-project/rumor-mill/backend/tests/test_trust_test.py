"""The pre-registered trust-signal test (bench/trust_test.py, plan/6) and the confirm split."""

from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

RUMOR_MILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUMOR_MILL))

from bench import make_samples, trust_test  # noqa: E402

SAMPLES = RUMOR_MILL / "bench" / "samples"


def test_single_stratum_is_one_sided_fisher():
    # 3/3 right when accepted, 0/3 when escalated: only the observed table is that extreme
    p, t = trust_test.stratified_p([(3, 3, 0, 3)])
    assert t == 3 and abs(p - 1 / comb(6, 3)) < 1e-12
    # no association at all: p is large
    assert trust_test.stratified_p([(2, 4, 2, 4)])[0] > 0.5


def test_strata_without_both_groups_drop_out():
    alone = trust_test.stratified_p([(3, 3, 0, 3)])
    assert trust_test.stratified_p([(3, 3, 0, 3), (5, 10, 0, 0), (0, 0, 2, 4)]) == alone


def test_stratifying_is_stronger_than_either_half():
    a, b = (8, 10, 2, 6), (7, 9, 1, 5)
    both = trust_test.stratified_p([a, b])[0]
    assert both < trust_test.stratified_p([a])[0] and both < trust_test.stratified_p([b])[0]


def test_table_counts_missing_verdicts_as_wrong_and_failures_as_not_accepted():
    gold = {"1": "REFUTES", "2": "SUPPORTS", "3": "REFUTES", "4": "SUPPORTS"}
    run = lambda cid, status, label, rm_status="succeeded", repeat=1: {  # noqa: E731
        "claim_id": cid, "job_id": f"fever:{cid}:r{repeat}", "repeat": repeat, "status": status,
        "workers": {"rumor_mill": {"status": rm_status, "label": label}}}
    rows = [run("1", "accepted", "refuted"), run("2", "needs_review", "supported"),
            run("3", "failed", None, rm_status="inconclusive"), run("4", "accepted", "refuted"),
            run("1", "accepted", "supported", repeat=2)]  # later repeats are ignored
    t = trust_test.table(rows, gold, "fever")
    assert t == {"dataset": "fever", "n": 4, "accepted": 2, "accepted_right": 1,
                 "escalated": 2, "escalated_right": 1, "rumor_mill_right": 2}


def test_confirm_split_is_disjoint_from_every_frozen_split():
    for ds in ("fever", "averitec"):
        confirm = [json.loads(line) for line in (SAMPLES / f"{ds}_confirm_claims.jsonl").read_text().splitlines()]
        used = set()
        for split in (s for s in make_samples.FROZEN_ORDER if s != "confirm"):
            path = SAMPLES / f"{ds}_{split}_claims.jsonl"
            if path.exists():
                used |= {json.loads(line)["claim_id"] for line in path.read_text().splitlines() if line.strip()}
        assert confirm and not {c["claim_id"] for c in confirm} & used
        assert not any({"label", "qa", "evidence"} & set(c) for c in confirm)


# -- plan/7: multi-agent vs single-agent power test -------------------------------------

from bench import power_test  # noqa: E402


def test_one_sided_mcnemar_and_holm():
    assert power_test.mcnemar_one_sided(5, 0) == 1 / 32
    assert power_test.mcnemar_one_sided(0, 0) == 1.0
    assert power_test.mcnemar_one_sided(3, 3) > 0.5
    assert power_test.holm({"a": 0.02, "b": 0.04}) == {"a": True, "b": True}
    assert power_test.holm({"a": 0.03, "b": 0.04}) == {"a": False, "b": False}  # smallest must beat 0.025
    assert power_test.holm({"a": 0.001, "b": 0.06}) == {"a": True, "b": False}


def test_power_scoring_counts_missing_and_failed_as_wrong():
    gold = {"1": "REFUTES", "2": "SUPPORTS", "3": "REFUTES"}
    runs = [{"claim_id": "1", "config_id": "B4", "repeat": 1, "label": "refuted"},
            {"claim_id": "1", "config_id": "B0", "repeat": 1, "label": "supported"},
            {"claim_id": "2", "config_id": "B4", "repeat": 1, "label": None},
            {"claim_id": "2", "config_id": "B0", "repeat": 1, "label": "supported"},
            {"claim_id": "3", "config_id": "B4", "repeat": 2, "label": "refuted"}]  # repeat 2 ignored
    control = [{"claim_id": "1", "repeat": 1, "workers": {"agents_sdk": {"status": "failed", "label": "refuted"}}},
               {"claim_id": "2", "repeat": 1, "workers": {"agents_sdk": {"status": "succeeded", "label": "supported"}}}]
    by = power_test.correctness(runs, control, gold, "fever")
    assert by == {"1": {"B4": True, "B0": False, "SDK": False}, "2": {"B4": False, "B0": True, "SDK": True},
                  "3": {"B4": False, "B0": False, "SDK": False}}
    res = power_test.analyse(by)
    assert res["tests"]["H1_B4_vs_SDK"]["wins"] == 1 and res["tests"]["H1_B4_vs_SDK"]["losses"] == 1


def test_power_split_is_disjoint_from_every_earlier_split():
    power = {json.loads(line)["claim_id"] for line in (SAMPLES / "fever_power_claims.jsonl").read_text().splitlines()}
    used = set()
    for split in make_samples.FROZEN_ORDER:
        path = SAMPLES / f"fever_{split}_claims.jsonl"
        if path.exists():
            used |= {json.loads(line)["claim_id"] for line in path.read_text().splitlines() if line.strip()}
    assert len(power) == 350 and not power & used
