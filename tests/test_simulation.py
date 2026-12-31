"""Requirement 4: the simulation engine and insufficient memory."""

import pytest

from oom_sim.errors import InsufficientMemoryError, SimulatorError
from oom_sim.models import OOM_KILLED
from oom_sim.simulation import Simulator

from .conftest import by_name


def test_oom_frees_memory_and_records_statistics(sim):
    result = sim.start_process("new-app", 700, 5, strategy_key="highest_memory")
    assert result.success and [e.victim_name for e in result.events] == ["firefox"]
    event = result.events[0]
    assert (event.before.used_mb, event.after.used_mb) == (3750, 2550)
    assert event.recovered_mb == 1200
    assert by_name(sim, "firefox").status == OOM_KILLED
    assert sim.memory.used_mb() == 3250


def test_oom_kills_repeatedly_until_request_fits(sim):
    result = sim.start_process("new-app", 700, 5, strategy_key="priority")
    assert [e.victim_name for e in result.events] == ["backup-job", "video-encoder"]
    assert result.recovered_mb == 1000


def test_auto_oom_off_refuses_and_changes_nothing(sim):
    with pytest.raises(InsufficientMemoryError):
        sim.start_process("new-app", 700, 5, auto_oom=False)
    with pytest.raises(InsufficientMemoryError):
        sim.grow_process(by_name(sim, "firefox").pid, 700, auto_oom=False)
    assert sim.memory.used_mb() == 3750 and len(sim.processes.all()) == 6


def test_impossible_request_kills_nothing(sim):
    # 650 MB is protected, so at most 3446 MB can ever be free.
    with pytest.raises(InsufficientMemoryError):
        sim.start_process("monster", 3447, 5)
    assert sim.memory.used_mb() == 3750 and sim.history.get_events() == []


def test_largest_possible_request_succeeds(sim):
    result = sim.start_process("monster", 3446, 5)
    assert result.success and len(result.events) == 4 and sim.memory.available_mb() == 0


def test_all_protected_means_no_victim():
    sim = Simulator(1000)
    sim.start_process("a", 900, 5, protected=True)
    with pytest.raises(SimulatorError, match="protected"):
        sim.trigger_oom()
    with pytest.raises(InsufficientMemoryError):
        sim.start_process("b", 200, 5)
    assert sim.memory.used_mb() == 900 and not sim.has_eligible_victim()


def test_trigger_with_nothing_running():
    with pytest.raises(SimulatorError, match="nothing is running"):
        Simulator(1000).trigger_oom()


def test_grow_without_pressure(sim):
    pid = by_name(sim, "firefox").pid
    assert sim.grow_process(pid, 100).events == []
    assert sim.processes.get_running(pid).memory_mb == 1300


def test_grow_kills_others(sim):
    pid = by_name(sim, "mysql-server").pid
    result = sim.grow_process(pid, 500, "linux_score")
    assert result.success and result.events[0].victim_name == "video-encoder"
    assert by_name(sim, "mysql-server").memory_mb == 1400


def test_growing_process_can_be_the_victim(sim):
    pid = by_name(sim, "firefox").pid
    result = sim.grow_process(pid, 500, "highest_memory")
    assert not result.success and [e.victim_pid for e in result.events] == [pid]
    assert by_name(sim, "firefox").memory_mb == 1200


def test_impossible_growth_kills_nothing(sim):
    with pytest.raises(InsufficientMemoryError):
        sim.grow_process(by_name(sim, "firefox").pid, 5000)
    assert sim.memory.used_mb() == 3750


@pytest.mark.parametrize("extra", [0, -5])
def test_growth_must_be_positive(sim, extra):
    with pytest.raises(SimulatorError):
        sim.grow_process(by_name(sim, "firefox").pid, extra)


def test_timeline_records_oom(sim):
    sim.trigger_oom("priority")
    assert sim.timeline[-1]["event"] == "OOM killed backup-job"
    assert sim.timeline[-1]["used_mb"] == 3550


def test_database_failure_does_not_stop_simulation(sim, monkeypatch):
    def broken(event):
        raise OSError("disk full")
    monkeypatch.setattr(sim.history, "add_event", broken)
    result = sim.trigger_oom("priority")
    assert result.events and "disk full" in result.warnings[0]
