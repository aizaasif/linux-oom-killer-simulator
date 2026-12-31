"""Run all three strategies on identical copies of the current state."""

import copy
from dataclasses import dataclass

from .errors import SimulatorError
from .process_manager import validate_memory
from .simulation import OOMEvent, Simulator
from .strategies import STRATEGIES


@dataclass(frozen=True)
class ComparisonRow:
    strategy_key: str
    strategy: str
    events: list[OOMEvent]
    recovered_mb: int
    request_satisfied: bool | None   # None when no memory request was made
    available_after_mb: int
    note: str

    @property
    def first_victim(self) -> str:
        if not self.events:
            return "None"
        first = self.events[0]
        return f"{first.victim_name} (PID {first.victim_pid})"


def clone(simulator: Simulator) -> Simulator:
    """Deep copy without the database, so comparisons are never saved as history."""
    twin = Simulator(simulator.memory.total_mb)
    twin.processes = copy.deepcopy(simulator.processes)
    twin.memory.processes = twin.processes
    return twin


def compare_strategies(simulator: Simulator, request_mb: int | None = None) -> list[ComparisonRow]:
    """request_mb=None picks one victim each; a number simulates that new allocation."""
    if request_mb is not None:
        validate_memory(request_mb)
    rows = []
    for key, strategy in STRATEGIES.items():
        twin = clone(simulator)
        events, satisfied, note = [], None, ""
        try:
            if request_mb is None:
                events = twin.trigger_oom(key).events
                note = events[0].reason
            else:
                result = twin.start_process("incoming-request", request_mb, 5, strategy_key=key)
                events, satisfied = result.events, True
                note = (" ".join(e.reason for e in events)
                        or "Enough RAM was already free, so no process had to be killed.")
        except SimulatorError as error:
            satisfied = None if request_mb is None else False
            note = str(error)
        rows.append(ComparisonRow(
            key, strategy.label, events, sum(e.recovered_mb for e in events),
            satisfied, twin.memory.available_mb(), note,
        ))
    return rows
