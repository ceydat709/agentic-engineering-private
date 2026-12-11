"""AC-5 (target: fake): failure cases end in the right status, never `running`,
and never with an unvalidated verdict."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import textwrap
import time

from rumor_mill.events import EventType
from rumor_mill.llm.fake import always
from rumor_mill.orchestrator import run_investigation
from rumor_mill.schemas import AgentRole, InvestigationStatus, RunConfig
from rumor_mill.store import Store, make_engine
from tests.fakes import default_corpus, default_llm


async def test_cancelled_run_ends_cancelled():
    store = Store(make_engine("sqlite://"))
    task = asyncio.create_task(run_investigation("c", RunConfig(), default_corpus(), default_llm(delay=0.05), store, investigation_id="inv_c"))
    await asyncio.sleep(0.15)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    inv = store.get_investigation("inv_c")
    assert inv.status == InvestigationStatus.CANCELLED and inv.verdict is None


async def test_repeatedly_invalid_adjudicator_is_inconclusive():
    store = Store(make_engine("sqlite://"))
    llm = default_llm(**{AgentRole.ADJUDICATOR: always({"output": {"decision": "maybe"}})})
    res = await run_investigation("c", RunConfig(), default_corpus(), llm, store)
    assert res.status == InvestigationStatus.INCONCLUSIVE and res.verdict is None
    assert len(llm.calls_for(AgentRole.ADJUDICATOR)) == 2  # original + one repair
    types = [e.event_type for e in store.events(res.investigation_id)]
    assert EventType.VERDICT_ISSUED not in types and EventType.AGENT_FAILED in types
    assert store.get_investigation(res.investigation_id).verdict is None


async def test_crash_inside_a_stage_ends_failed():
    store = Store(make_engine("sqlite://"))

    class Boom:
        name, live = "boom", False

        async def search(self, q, *, claim_id=None):
            raise ZeroDivisionError("adapter bug")

        async def open(self, r):
            return None

    res = await run_investigation("c", RunConfig(), Boom(), default_llm(), store)
    assert res.status == InvestigationStatus.FAILED and "ZeroDivisionError" in res.reason


def test_killed_backend_is_marked_failed_on_restart(tmp_path):
    db = tmp_path / "rm.sqlite"
    child = textwrap.dedent(f"""
        import asyncio
        from rumor_mill.orchestrator import run_investigation
        from rumor_mill.schemas import RunConfig
        from rumor_mill.store import Store, make_engine
        from rumor_mill.devfakes import default_corpus, default_llm
        store = Store(make_engine("sqlite:///{db}"))
        asyncio.run(run_investigation("c", RunConfig(), default_corpus(), default_llm(delay=1.0), store, investigation_id="inv_k"))
    """)
    proc = subprocess.Popen([sys.executable, "-c", child])
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            time.sleep(0.2)
            if db.exists():
                s = Store(make_engine(f"sqlite:///{db}"))
                if s.get_investigation("inv_k") and len(s.events("inv_k")) >= 3:
                    break
        else:
            raise AssertionError("child never started the run")
        proc.kill()  # SIGKILL: no cleanup runs in the child
        proc.wait(10)
    finally:
        if proc.poll() is None:
            proc.kill()

    store = Store(make_engine(f"sqlite:///{db}"))
    assert store.get_investigation("inv_k").status == InvestigationStatus.RUNNING  # left behind by the kill
    assert store.fail_unfinished() == ["inv_k"]  # what app startup runs
    inv = store.get_investigation("inv_k")
    assert inv.status == InvestigationStatus.FAILED and inv.verdict is None
    events = store.events("inv_k")
    assert events[-1].payload["status"] == "failed" and "restarted" in events[-1].payload["reason"]
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))  # still replayable
