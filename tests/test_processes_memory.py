"""Requirements 1 and 2: process management and memory management."""

import pytest

from oom_sim.errors import (InsufficientMemoryError, InvalidProcessError,
                            ProcessNotFoundError, SimulatorError)
from oom_sim.models import RUNNING, STOPPED
from oom_sim.simulation import Simulator


def test_create_assigns_unique_increasing_pids():
    sim = Simulator(1000)
    a = sim.processes.create("a", 100, 5)
    b = sim.processes.create("  b  ", 100, 5)
    assert (a.pid, b.pid) == (1000, 1001)
    assert b.name == "b" and b.status == RUNNING


def test_pids_are_not_reused_after_reset():
    sim = Simulator(1000)
    old = sim.processes.create("a", 100, 5).pid
    sim.reset()
    assert sim.processes.create("b", 100, 5).pid > old


@pytest.mark.parametrize("name, memory, priority", [
    ("", 100, 5), ("   ", 100, 5), ("x" * 41, 100, 5), ("a", 0, 5), ("a", -1, 5),
    ("a", 1.5, 5), ("a", True, 5), ("a", 100, 0), ("a", 100, 11), ("a", 100, "high"),
])
def test_invalid_process_is_rejected(name, memory, priority):
    sim = Simulator(1000)
    with pytest.raises(InvalidProcessError):
        sim.start_process(name, memory, priority)
    assert sim.processes.all() == []


def test_protect_and_unprotect():
    sim = Simulator(1000)
    pid = sim.processes.create("a", 100, 5).pid
    sim.processes.set_protected(pid, True)
    assert sim.processes.get_running(pid).protected
    sim.processes.set_protected(pid, False)
    assert not sim.processes.get_running(pid).protected


def test_allocate_and_release_memory():
    sim = Simulator(1000)
    pid = sim.start_process("a", 250, 5).process.pid
    stats = sim.memory.stats()
    assert (stats.used_mb, stats.available_mb, stats.utilization) == (250, 750, 25.0)
    assert sim.stop_process(pid).status == STOPPED
    assert sim.memory.stats().used_mb == 0
    with pytest.raises(ProcessNotFoundError):
        sim.stop_process(pid)


def test_exact_fit_does_not_trigger_oom():
    sim = Simulator(1000)
    result = sim.start_process("a", 1000, 5)
    assert result.events == [] and sim.memory.available_mb() == 0


@pytest.mark.parametrize("used, level", [(749, "Normal"), (750, "High"), (900, "Critical")])
def test_memory_pressure_levels(used, level):
    sim = Simulator(1000)
    sim.start_process("a", used, 5)
    assert sim.memory.stats().pressure == level


def test_total_ram_validation(sim):
    with pytest.raises(InsufficientMemoryError):
        sim.set_total_ram(1000)          # less than what is already used
    with pytest.raises(SimulatorError):
        sim.set_total_ram(0)
    sim.set_total_ram(8192)
    assert sim.memory.available_mb() == 8192 - 3750


def test_load_processes_is_all_or_nothing(sim):
    before = sim.processes.all()
    with pytest.raises(InsufficientMemoryError):
        sim.load_processes(100, [{"name": "big", "memory_mb": 500, "priority": 5}])
    assert sim.processes.all() == before and sim.memory.total_mb == 4096
