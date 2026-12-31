"""Process management: create, find, protect and stop processes."""

from .errors import InvalidProcessError, ProcessNotFoundError
from .models import MAX_PRIORITY, MIN_PRIORITY, STOPPED, Process

FIRST_PID = 1000
MAX_NAME_LENGTH = 40


def _is_whole_number(value) -> bool:
    # bool is a subclass of int in Python, so it has to be excluded by hand.
    return isinstance(value, int) and not isinstance(value, bool)


def validate_memory(memory_mb) -> None:
    if not _is_whole_number(memory_mb) or memory_mb <= 0:
        raise InvalidProcessError("Memory must be a whole number of MB greater than 0.")


def validate_process(name, memory_mb, priority) -> str:
    """Check the inputs and return the cleaned-up name."""
    if not isinstance(name, str) or not name.strip():
        raise InvalidProcessError("Process name cannot be empty.")
    name = name.strip()
    if len(name) > MAX_NAME_LENGTH:
        raise InvalidProcessError(f"Process name can be at most {MAX_NAME_LENGTH} characters.")
    validate_memory(memory_mb)
    if not _is_whole_number(priority) or not MIN_PRIORITY <= priority <= MAX_PRIORITY:
        raise InvalidProcessError(
            f"Priority must be a whole number from {MIN_PRIORITY} to {MAX_PRIORITY}."
        )
    return name


class ProcessManager:
    """Keeps the process table. PIDs only go up and are never reused."""

    def __init__(self, first_pid: int = FIRST_PID):
        self._processes: dict[int, Process] = {}
        self._next_pid = first_pid

    def create(self, name: str, memory_mb: int, priority: int, protected: bool = False) -> Process:
        name = validate_process(name, memory_mb, priority)
        process = Process(self._next_pid, name, memory_mb, priority, bool(protected))
        self._processes[process.pid] = process
        self._next_pid += 1
        return process

    def get_running(self, pid: int) -> Process:
        process = self._processes.get(pid)
        if process is None or not process.is_running:
            raise ProcessNotFoundError(f"There is no running process with PID {pid}.")
        return process

    def all(self) -> list[Process]:
        return list(self._processes.values())

    def running(self) -> list[Process]:
        return [p for p in self._processes.values() if p.is_running]

    def set_protected(self, pid: int, protected: bool) -> None:
        self.get_running(pid).protected = bool(protected)

    def terminate(self, pid: int, status: str = STOPPED) -> Process:
        process = self.get_running(pid)
        process.status = status
        return process

    def clear(self) -> None:
        """Empty the table. The PID counter is kept so PIDs stay unique."""
        self._processes.clear()
