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
        for split in make_samples.FROZEN_ORDER:
            path = SAMPLES / f"{ds}_{split}_claims.jsonl"
            if path.exists():
                used |= {json.loads(line)["claim_id"] for line in path.read_text().splitlines() if line.strip()}
        assert confirm and not {c["claim_id"] for c in confirm} & used
        assert not any({"label", "qa", "evidence"} & set(c) for c in confirm)
