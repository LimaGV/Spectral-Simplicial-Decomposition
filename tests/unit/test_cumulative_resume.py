from concurrent.futures import Future
import importlib.util
import json
from types import SimpleNamespace

import pytest

from dse.checkpoint import atomic_json
from dse.environment import ROOT


@pytest.fixture
def scheduler():
    path = ROOT / "ops/resume_cumulative_archive_pilot.py"
    spec = importlib.util.spec_from_file_location("cumulative_resume", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_transient_low_memory_waits_and_pools_close_before_next_admission(
    tmp_path, monkeypatch, scheduler
):
    state = dict(open=False, available=20, closed=0, sleeps=0)

    def memory():
        assert not state["open"], "Admission incorrectly double-counts an existing worker"
        return dict(available_bytes=state["available"], total_bytes=100)

    def pause(seconds):
        assert seconds == 5
        state["sleeps"] += 1
        state["available"] = 40

    class Pool:
        def __init__(self, **kwargs):
            assert kwargs["max_workers"] == 1

        def __enter__(self):
            state["open"] = True
            return self

        def submit(self, fn, job):
            f = Future()
            f.set_result(fn(job))
            return f

        def __exit__(self, *args):
            state["open"] = False
            state["closed"] += 1

    m = SimpleNamespace(
        REPORT=tmp_path,
        settings=lambda: dict(system_memory_reserve_bytes=20, worker_memory_estimate_bytes=15),
        memory_status=memory,
        atomic_json=atomic_json,
    )
    monkeypatch.setattr(scheduler, "_engine", m)
    monkeypatch.setattr(scheduler, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(scheduler.time, "sleep", pause)
    scheduler.run_stage(
        [dict(key="a"), dict(key="b")], lambda j: dict(case=j["key"], failure=None), "igd", 2
    )
    assert state["sleeps"] == 1 and state["closed"] == 2
    status = json.loads((tmp_path / "igd_status.json").read_text())
    assert status["state"] == "completed" and status["completed"] == 2


def test_completed_cases_are_revalidated_without_creating_workers(tmp_path, monkeypatch, scheduler):
    target = tmp_path / "cases/search/done.json"
    atomic_json(target, dict(status="completed"))
    calls = []

    def reuse(job):
        calls.append(job["key"])
        return dict(case=job["key"], reused=True, failure=None)

    m = SimpleNamespace(
        REPORT=tmp_path,
        execute_case=reuse,
        settings=lambda: {},
        memory_status=lambda: dict(available_bytes=0),
        atomic_json=atomic_json,
    )
    monkeypatch.setattr(scheduler, "_engine", m)
    monkeypatch.setattr(
        scheduler,
        "ProcessPoolExecutor",
        lambda **kw: pytest.fail("A completed case started a worker"),
    )
    scheduler.run_stage([dict(key="done")], reuse, "search", 2)
    assert calls == ["done"]
    status = json.loads((tmp_path / "search_status.json").read_text())
    assert status["reused"] == 1 and status["completed"] == 1


def test_completed_corruption_is_not_converted_into_a_new_search(tmp_path, monkeypatch, scheduler):
    atomic_json(tmp_path / "cases/search/done.json", dict(status="completed"))

    def corrupt(job):
        raise ValueError("Completed history/result integrity changed")

    monkeypatch.setattr(
        scheduler, "_engine", SimpleNamespace(REPORT=tmp_path, execute_case=corrupt)
    )
    with pytest.raises(ValueError, match="integrity changed"):
        scheduler.completed_case(dict(key="done"))


def test_stop_file_prevents_admitting_another_job(tmp_path, monkeypatch, scheduler):
    (tmp_path / "STOP_NEW_SEARCHES").touch()
    m = SimpleNamespace(
        REPORT=tmp_path,
        settings=lambda: {},
        atomic_json=atomic_json,
        memory_status=lambda: dict(available_bytes=0),
    )
    monkeypatch.setattr(scheduler, "_engine", m)
    with pytest.raises(RuntimeError, match="STOP_NEW_SEARCHES"):
        scheduler.run_stage(
            [dict(key="new")], lambda j: pytest.fail("New search admitted"), "search", 1
        )
    assert json.loads((tmp_path / "search_status.json").read_text())["state"] == "stopped"
