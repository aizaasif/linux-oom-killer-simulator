"""Memory management: total, used and available RAM.

Used memory is always calculated from the running processes, so it can never
disagree with the process table. Stopping a process releases its memory.
"""

from dataclasses import dataclass

from .errors import InsufficientMemoryError, SimulatorError
from .process_manager import ProcessManager

HIGH_PRESSURE_PERCENT = 75
CRITICAL_PRESSURE_PERCENT = 90


@dataclass(frozen=True)
class MemoryStats:
    total_mb: int
    used_mb: int

    @property
    def available_mb(self) -> int:
        return self.total_mb - self.used_mb

    @property
    def utilization(self) -> float:
        return round(self.used_mb * 100 / self.total_mb, 2)

    @property
    def pressure(self) -> str:
        if self.utilization >= CRITICAL_PRESSURE_PERCENT:
            return "Critical"
        if self.utilization >= HIGH_PRESSURE_PERCENT:
            return "High"
        return "Normal"


class MemoryManager:
    def __init__(self, processes: ProcessManager, total_mb: int = 4096):
        self.processes = processes
        self.total_mb = 0
        self.set_total(total_mb)

    def set_total(self, total_mb: int) -> None:
        if not isinstance(total_mb, int) or isinstance(total_mb, bool) or total_mb <= 0:
            raise SimulatorError("Total RAM must be a whole number of MB greater than 0.")
        if total_mb < self.used_mb():
            raise InsufficientMemoryError(
                f"Total RAM cannot be {total_mb} MB because running processes already use "
                f"{self.used_mb()} MB."
            )
        self.total_mb = total_mb

    def used_mb(self) -> int:
        return sum(p.memory_mb for p in self.processes.running())

    def available_mb(self) -> int:
        return self.total_mb - self.used_mb()

    def can_allocate(self, size_mb: int) -> bool:
        return size_mb <= self.available_mb()

    def stats(self) -> MemoryStats:
        return MemoryStats(self.total_mb, self.used_mb())
