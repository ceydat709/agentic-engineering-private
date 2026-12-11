"""API keys never reach stored run reasons, worker errors, reviews or tool results (NFR-3, NFR-7).

Found during demo prep: a bad OpenAI key's error echoes part of the key, and the app stored and
showed it as the run's failure reason."""

from __future__ import annotations

import asyncio

from rumor_mill.control import ControlPlane, ControlStore, make_control_engine
from rumor_mill.control.fakes import ScriptedWorker
from rumor_mill.devfakes import default_corpus
from rumor_mill.orchestrator import run_investigation
from rumor_mill.redact import MASK, redact
from rumor_mill.schemas import RunConfig
from rumor_mill.store import Store, make_engine

OPENAI_ERR = ("Error code: 401 - Incorrect API key provided: sk-proj-AbC1********************************wXyZ. "
              "You can find your API key at https://platform.openai.com/account/api-keys.")


def test_redact_masks_provider_keys_and_configured_values(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "my-secret-tavily-value-123")
    out = redact(OPENAI_ERR + " tvly-dev-abcdef123456 Bearer abcdefghijklmnop my-secret-tavily-value-123")
    assert "sk-proj" not in out and "wXyZ" not in out and "tvly-" not in out
    assert "abcdefghijklmnop" not in out and "my-secret-tavily-value-123" not in out
    assert out.count(MASK) == 4 and "Incorrect API key provided" in out  # the useful part stays
    assert redact("no keys here; task-list and sk- alone are fine") == "no keys here; task-list and sk- alone are fine"


def test_words_ending_in_sk_are_not_keys():
    # real URLs from the Dec 3 confirm runs that the first version of the pattern mangled
    text = ("https://www.usatoday.com/story/news/factcheck/2020/05/30/fact-check-wearing-face-mask-co2/ "
            "https://www.armscontrol.org/issue-briefs/2019-12/assessing-risk-nuclear "
            "https://foreignaffairs.house.gov/wp-content/uploads/2020/11/China-Task-Force-Report.pdf "
            "a desk-based kiosk-mode review")
    assert redact(text) == text
    assert redact("key=sk-proj-abcdef123456 and (tvly-dev-abcdef123456)") == f"key={MASK} and ({MASK})"


class _BadKeyLLM:
    async def complete(self, request, response_model):  # noqa: ANN001
        raise RuntimeError(OPENAI_ERR)


def test_a_failed_investigation_does_not_store_or_stream_the_key(tmp_path):
    store = Store(make_engine(f"sqlite:///{tmp_path}/rm.sqlite"))
    streamed = []
    store.subscribe(streamed.append)
    result = asyncio.run(run_investigation("c", RunConfig(), default_corpus(), _BadKeyLLM(), store, investigation_id="inv"))
    inv = store.get_investigation("inv")
    stored = " ".join([inv.status_reason or ""] + [str(e.payload) for e in store.events("inv")] +
                      [str(e.payload) for e in streamed])
    assert result.status in ("failed", "inconclusive")
    assert "sk-proj" not in stored and "wXyZ" not in stored and MASK in stored  # the error did get through, redacted


def test_control_plane_worker_errors_and_reviews_are_redacted(tmp_path):
    store = ControlStore(make_control_engine(f"sqlite:///{tmp_path}/c.sqlite"))
    plane = ControlPlane(store, {"a": ScriptedWorker("a", fail=OPENAI_ERR), "b": ScriptedWorker("b")}, heartbeat_s=0.05)
    jid = plane.submit("claim")
    asyncio.run(plane.run(poll_s=0.01))
    job = store.job(jid)
    texts = [job["decision_reason"]] + [r["error"] or "" for r in store.worker_runs(jid)] + [r["reason"] for r in store.reviews()]
    assert job["status"] == "needs_review"
    assert all("sk-proj" not in t and "wXyZ" not in t for t in texts) and any(MASK in t for t in texts)
