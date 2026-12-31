"""The three victim-selection strategies.

Each strategy receives only ELIGIBLE (running, unprotected) processes and ranks
them. The first process in the ranking is the victim.

Priority scale: 1 = least important (killed first), 10 = most important.

This is an educational model, NOT the real Linux kernel algorithm.
"""

from abc import ABC, abstractmethod

from .models import Process

NEUTRAL_PRIORITY = 5        # this priority neither raises nor lowers the score
POINTS_PER_PRIORITY = 50    # score change for each priority step
MINIMUM_SCORE = 1.0         # every eligible process scores at least this


def memory_points(process: Process, total_mb: int) -> float:
    """Share of total RAM used by the process, on a 0-1000 scale."""
    return process.memory_mb * 1000 / total_mb


def priority_adjustment(process: Process) -> int:
    """+200 for priority 1, 0 for priority 5, -250 for priority 10."""
    return (NEUTRAL_PRIORITY - process.priority) * POINTS_PER_PRIORITY


def oom_score(process: Process, total_mb: int) -> float:
    """Educational OOM score. A protected process always scores 0."""
    if process.protected:
        return 0.0
    raw = memory_points(process, total_mb) + priority_adjustment(process)
    return round(max(MINIMUM_SCORE, raw), 2)


class Strategy(ABC):
    key: str
    label: str
    description: str

    @abstractmethod
    def sort_key(self, process: Process, total_mb: int) -> tuple:
        """The process with the LARGEST key is killed first."""

    @abstractmethod
    def explain(self, victim: Process, total_mb: int) -> str:
        """Say in plain English why this victim was chosen."""

    def score(self, process: Process, total_mb: int) -> float | None:
        """Only the scoring strategy has a score."""
        return None

    def rank(self, candidates: list[Process], total_mb: int) -> list[Process]:
        return sorted(candidates, key=lambda p: self.sort_key(p, total_mb), reverse=True)


class HighestMemoryStrategy(Strategy):
    key = "highest_memory"
    label = "Highest Memory Usage"
    description = (
        "Kills the eligible process using the most RAM. "
        "Ties: lower priority first, then the newest PID."
    )

    def sort_key(self, process, total_mb):
        return (process.memory_mb, -process.priority, process.pid)

    def explain(self, victim, total_mb):
        return (
            f"{victim.name} (PID {victim.pid}) uses the most memory among eligible "
            f"processes: {victim.memory_mb} MB ({victim.memory_mb * 100 / total_mb:.1f}% of RAM)."
        )


class PriorityStrategy(Strategy):
    key = "priority"
    label = "Priority-Based"
    description = (
        "Kills the eligible process with the lowest priority number (1 = least important). "
        "Ties: more memory first, then the newest PID."
    )

    def sort_key(self, process, total_mb):
        return (-process.priority, process.memory_mb, process.pid)

    def explain(self, victim, total_mb):
        return (
            f"{victim.name} (PID {victim.pid}) has the lowest priority among eligible "
            f"processes: {victim.priority} on a scale where 1 is least important. "
            f"It uses {victim.memory_mb} MB."
        )


class LinuxInspiredStrategy(Strategy):
    key = "linux_score"
    label = "Linux-Inspired OOM Score"
    description = (
        "Score = (memory / total RAM x 1000) + (5 - priority) x 50, minimum 1. "
        "Protected processes are never scored for killing. The highest score is killed."
    )

    def sort_key(self, process, total_mb):
        return (oom_score(process, total_mb), process.memory_mb, -process.priority, process.pid)

    def score(self, process, total_mb):
        return oom_score(process, total_mb)

    def explain(self, victim, total_mb):
        return (
            f"{victim.name} (PID {victim.pid}) has the highest OOM score among eligible "
            f"processes: {oom_score(victim, total_mb):.2f} "
            f"(memory points {memory_points(victim, total_mb):.2f}, "
            f"priority adjustment {priority_adjustment(victim):+d}, minimum score 1)."
        )


STRATEGIES: dict[str, Strategy] = {
    s.key: s for s in (HighestMemoryStrategy(), PriorityStrategy(), LinuxInspiredStrategy())
}
