"""pass@k report: the three measures differ, no verdict is wrong, partial batches are refused."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bench.pass_at_k import score  # noqa: E402

GOLD = {c: {"label": "SUPPORTS"} for c in ("a", "b")}


def run(claim, repeat, label):
    return {"key": f"{claim}:{repeat}", "attempt": 1, "status": "completed" if label else "inconclusive", "claim_id": claim,
            "repeat": repeat, "label": label, "model": "m", "config_id": "B4", "dataset": "fever",
            "usage": {"cost_usd": 0.5}, "latency_seconds": 2.0}


RUNS = [run("a", 1, "supported"), run("a", 2, "supported"), run("b", 1, "supported"), run("b", 2, None)]


def test_measures():
    (r,) = score(RUNS, GOLD, 2)
    assert (r["pass_at_1"], r["pass_at_k"], r["pass_hat_k"], r["no_verdict_runs"]) == (0.75, 1.0, 0.5, 1)


def test_partial_batch_is_refused():
    with pytest.raises(SystemExit, match="lack 2 finished"):
        score(RUNS[:-1], GOLD, 2)


def test_models_with_the_same_run_keys_stay_apart():
    other = [{**r, "model": "n", "label": "refuted"} for r in RUNS]
    assert [(r["model"], r["pass_at_1"]) for r in score(RUNS + other, GOLD, 2)] == [("m", 0.75), ("n", 0.0)]
