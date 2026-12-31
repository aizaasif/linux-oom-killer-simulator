"""Requirements 6 and 7: strategy comparison and SQLite event history."""

import pytest

from oom_sim.comparison import compare_strategies
from oom_sim.config_loader import load_config
from oom_sim.database import EventDatabase
from oom_sim.errors import SimulatorError


def test_event_is_stored_with_all_fields(sim):
    sim.trigger_oom("linux_score")
    row = sim.history.get_events()[0]
    assert row["event_id"] == 1 and row["timestamp"]
    assert row["victim_name"] == "video-encoder" and row["victim_pid"] == 1004
    assert row["recovered_mb"] == 800 and row["oom_score"] == 345.31
    assert row["strategy"] == "Linux-Inspired OOM Score" and row["reason"]
    assert (row["used_before_mb"], row["used_after_mb"]) == (3750, 2950)
    assert (row["available_before_mb"], row["available_after_mb"]) == (346, 1146)


def test_history_persists_order_and_clear(sim):
    sim.trigger_oom("priority")
    sim.trigger_oom("priority")
    reopened = EventDatabase(sim.history.path)
    assert [r["event_id"] for r in reopened.get_events()] == [2, 1]
    assert reopened.max_victim_pid() == 1005
    reopened.clear()
    assert reopened.get_events() == [] and reopened.max_victim_pid() is None


def test_special_characters_are_stored_safely(database):
    from oom_sim.simulation import Simulator
    sim = Simulator(1000, database)
    name = "x'); DROP TABLE oom_events;--"
    sim.start_process(name, 100, 1)
    sim.trigger_oom()
    assert database.get_events()[0]["victim_name"] == name


def test_comparison_single_victim(sim):
    rows = compare_strategies(sim)
    assert [r.events[0].victim_name for r in rows] == ["firefox", "backup-job", "video-encoder"]
    assert [r.recovered_mb for r in rows] == [1200, 200, 800]
    assert all(r.request_satisfied is None and r.note for r in rows)


def test_comparison_with_request(sim):
    rows = compare_strategies(sim, 700)
    assert [r.recovered_mb for r in rows] == [1200, 1000, 800]
    assert all(r.request_satisfied for r in rows)


def test_comparison_does_not_change_state_or_history(sim):
    before = [(p.pid, p.status, p.memory_mb) for p in sim.processes.all()]
    timeline = list(sim.timeline)
    compare_strategies(sim, 2000)
    compare_strategies(sim)
    assert [(p.pid, p.status, p.memory_mb) for p in sim.processes.all()] == before
    assert sim.timeline == timeline and sim.history.get_events() == []


def test_comparison_impossible_request(sim):
    rows = compare_strategies(sim, 5000)
    assert all(r.request_satisfied is False and not r.events for r in rows)
    assert all("Impossible" in r.note for r in rows)


def test_bad_config_file(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(SimulatorError):
        load_config(bad)
