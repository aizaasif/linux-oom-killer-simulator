"""Requirement 3: the three strategies and protected processes."""

import pytest

from oom_sim.decision_engine import decide
from oom_sim.errors import SimulatorError
from oom_sim.models import Process
from oom_sim.strategies import STRATEGIES, oom_score


@pytest.mark.parametrize("key, expected", [
    ("highest_memory", "firefox"),
    ("priority", "backup-job"),
    ("linux_score", "video-encoder"),
])
def test_each_strategy_picks_its_victim(sim, key, expected):
    decision = decide(sim.processes.running(), 4096, key)
    assert decision.victim.name == expected
    assert expected in decision.reason


def test_score_formula():
    process = Process(1, "p", 1024, 2)
    assert oom_score(process, 4096) == 400.0       # 250 memory points + 150
    assert oom_score(Process(2, "q", 1, 10), 4096) == 1.0          # minimum
    assert oom_score(Process(3, "r", 4000, 1, True), 4096) == 0.0  # protected


def test_only_scoring_strategy_reports_a_score(sim):
    assert decide(sim.processes.running(), 4096, "highest_memory").score is None
    assert decide(sim.processes.running(), 4096, "priority").score is None
    assert decide(sim.processes.running(), 4096, "linux_score").score == 345.31


@pytest.mark.parametrize("key", STRATEGIES)
def test_protected_process_is_never_chosen(key):
    processes = [Process(1, "huge", 900, 1, protected=True), Process(2, "small", 10, 10)]
    assert decide(processes, 1000, key).victim.name == "small"


@pytest.mark.parametrize("key", STRATEGIES)
def test_no_eligible_victim(key):
    decision = decide([Process(1, "a", 10, 1, protected=True)], 1000, key)
    assert decision.victim is None and "No eligible victim" in decision.reason


@pytest.mark.parametrize("key", STRATEGIES)
def test_complete_tie_picks_newest_pid(key):
    processes = [Process(1, "old", 100, 5), Process(2, "new", 100, 5)]
    assert decide(processes, 1000, key).victim.pid == 2


def test_unknown_strategy():
    with pytest.raises(SimulatorError):
        decide([], 1000, "random")
