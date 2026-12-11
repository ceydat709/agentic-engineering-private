import threading
from rumor_mill.store import make_engine, Store
from rumor_mill.control.db import ControlStore, make_control_engine


def _race(tmp_path, open_db, rounds=10, n=8):
    for r in range(rounds):
        url = f"sqlite:///{tmp_path}/race{r}.sqlite"
        barrier, errors = threading.Barrier(n), []

        def go():
            barrier.wait()
            try:
                open_db(url)
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        ts = [threading.Thread(target=go) for _ in range(n)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert not errors, errors[0]


def test_many_processes_can_open_a_new_database_at_once(tmp_path):
    _race(tmp_path, lambda url: Store(make_engine(url)))


def test_many_processes_can_open_a_new_control_database_at_once(tmp_path):
    _race(tmp_path, lambda url: ControlStore(make_control_engine(url)))
