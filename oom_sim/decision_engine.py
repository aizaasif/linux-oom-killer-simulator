"""OOM Decision Engine: filter out ineligible processes, then ask a strategy."""

from dataclasses import dataclass

from .errors import SimulatorError
from .models import Process
from .strategies import STRATEGIES, Strategy


@dataclass(frozen=True)
class Decision:
    victim: Process | None
    strategy: Strategy
    score: float | None
    reason: str


def get_strategy(key: str) -> Strategy:
    try:
        return STRATEGIES[key]
    except KeyError:
        raise SimulatorError(f"Unknown OOM strategy: {key!r}") from None


def eligible_processes(processes: list[Process]) -> list[Process]:
    """Only running and unprotected processes may be killed."""
    return [p for p in processes if p.is_running and not p.protected]


def decide(processes: list[Process], total_mb: int, strategy_key: str) -> Decision:
    strategy = get_strategy(strategy_key)
    candidates = eligible_processes(processes)
    if not candidates:
        return Decision(
            None, strategy, None,
            "No eligible victim: every running process is protected, or nothing is running.",
        )
    victim = strategy.rank(candidates, total_mb)[0]
    return Decision(
        victim, strategy, strategy.score(victim, total_mb), strategy.explain(victim, total_mb)
    )
