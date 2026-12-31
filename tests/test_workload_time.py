"""Discrete time, logs, file input, seeded random input and bad cases."""

import pytest

from oom_sim.errors import SimulatorError
from oom_sim.strategies import STRATEGIES
from oom_sim.timed import compare_workload, run_workload
from oom_sim.workload import parse_csv, parse_json, random_workload, to_csv

from .conftest import ROOT

HEADER = "arrival,name,memory_mb,priority,protected,duration,growth_mb\n"


def load(name):
    return parse_json((ROOT / "workloads" / f"{name}.json").read_text())


def metrics(name):
    return {r.strategy_key: r.metrics for r in compare_workload(load(name))}


def test_same_seed_same_result():
    first, second = random_workload(7), random_workload(7)
    assert first == second
    assert [r.log for r in compare_workload(first)] == [r.log for r in compare_workload(second)]
    assert random_workload(8).jobs != first.jobs


def test_csv_round_trip():
    workload = random_workload(3)
    assert parse_csv(to_csv(workload), workload.total_ram_mb).jobs == workload.jobs


@pytest.mark.parametrize("row", [
    "x,a,10,5,no,3,0", "0,,10,5,no,3,0", "0,a,-1,5,no,3,0", "0,a,10,11,no,3,0",
    "0,a,10,5,maybe,3,0", "0,a,10,5,no,0,0", "0,a,10.5,5,no,3,0", "0,a",
    "0,a,\u00b2,5,no,3,0", "0,a," + "9" * 5000 + ",5,no,3,0",
])
def test_bad_csv_rows_are_rejected(row):
    with pytest.raises(SimulatorError):
        parse_csv(HEADER + row + "\n", 1000)


@pytest.mark.parametrize("text", [
    "", "{", "[]", "null", '{"jobs": []}', '{"total_ram_mb": 100, "jobs": []}',
    '{"total_ram_mb": 100, "jobs": [1]}', '{"total_ram_mb": 100, "jobs": {}}', "[" * 100000,
])
def test_bad_json_is_rejected(text):
    with pytest.raises(SimulatorError):
        parse_json(text)


def test_states_and_ticks():
    workload = parse_csv(HEADER + "0,a,60,5,no,2,0\n3,b,60,5,no,1,0\n3,huge,500,5,no,1,0\n", 100)
    run = run_workload(workload, "priority")
    assert [(e["tick"], e["process"], e["to"]) for e in run.log] == [
        (0, "a", "RUNNING"), (2, "a", "FINISHED"), (3, "b", "RUNNING"),
        (3, "huge", "REJECTED"), (4, "b", "FINISHED"),
    ]
    assert [t["tick"] for t in run.ticks] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize("key", STRATEGIES)
def test_every_job_is_accounted_for(key):
    for seed in range(50):
        run = run_workload(random_workload(seed, 30, 1024), key)
        m = run.metrics
        assert m["completed"] + m["killed"] + m["rejected"] + m["unfinished"] == m["jobs"]
        assert all(t["used_mb"] <= 1024 for t in run.ticks)


def test_bad_case_highest_memory():
    m = metrics("bad_case_highest_memory")
    assert m["highest_memory"]["important_killed"] == 1
    assert m["priority"]["important_killed"] == m["linux_score"]["important_killed"] == 0


def test_bad_case_priority():
    m = metrics("bad_case_priority")
    assert m["priority"]["killed"] == 5
    assert m["highest_memory"]["killed"] == m["linux_score"]["killed"] == 1


def test_bad_case_linux_score():
    m = metrics("bad_case_linux_score")
    assert m["linux_score"]["important_killed"] == 1
    assert m["priority"]["important_killed"] == 0


def test_protect_and_refusal_are_logged(sim):
    pid = sim.processes.running()[2].pid
    sim.set_protected(pid, True)
    assert sim.timeline[-1]["event"] == "firefox protected" and sim.timeline[-1]["time"]


def test_time_tab_runs(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("OOM_SIM_DB", str(tmp_path / "ui.db"))
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    for source in ("Random (seeded)", "Upload a file", "Included file"):
        app.radio(key="wl_source").set_value(source).run()
        assert not app.exception
