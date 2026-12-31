"""The Process data structure (a very small Process Control Block)."""

from dataclasses import dataclass

RUNNING = "Running"
OOM_KILLED = "OOM-Killed"
STOPPED = "Stopped"

MIN_PRIORITY = 1   # least important, chosen first as a victim
MAX_PRIORITY = 10  # most important, chosen last


@dataclass
class Process:
    pid: int
    name: str
    memory_mb: int
    priority: int
    protected: bool = False
    status: str = RUNNING

    @property
    def is_running(self) -> bool:
        return self.status == RUNNING
