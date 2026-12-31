"""Simulation engine: allocation, memory pressure and OOM events."""

from dataclasses import dataclass, field
from datetime import datetime

from .decision_engine import decide, eligible_processes, get_strategy
from .errors import InsufficientMemoryError, SimulatorError
from .memory_manager import MemoryManager, MemoryStats
from .models import OOM_KILLED, Process
from .process_manager import FIRST_PID, ProcessManager, validate_memory, validate_process


@dataclass(frozen=True)
class OOMEvent:
    timestamp: str
    victim_pid: int
    victim_name: str
    recovered_mb: int
    strategy: str          # human readable strategy name
    oom_score: float | None
    reason: str
    trigger: str           # what caused the OOM
    before: MemoryStats
    after: MemoryStats


@dataclass
class Result:
    """What happened during one request."""

    success: bool
    message: str
    events: list[OOMEvent] = field(default_factory=list)
    process: Process | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def recovered_mb(self) -> int:
        return sum(e.recovered_mb for e in self.events)


class Simulator:
    def __init__(self, total_mb: int = 4096, history=None, first_pid: int = FIRST_PID):
        self.processes = ProcessManager(first_pid)
        self.memory = MemoryManager(self.processes, total_mb)
        self.history = history            # an EventDatabase, or None
        self.timeline: list[dict] = []    # data for the utilization chart
        self._record("Start")

    # ----- bookkeeping -------------------------------------------------------
    def _record(self, label: str) -> None:
        stats = self.memory.stats()
        self.timeline.append({
            "step": len(self.timeline), "event": label,
            "time": datetime.now().isoformat(sep=" ", timespec="seconds"),
            "used_mb": stats.used_mb, "utilization": stats.utilization,
        })

    # ----- basic operations --------------------------------------------------
    def set_total_ram(self, total_mb: int) -> None:
        self.memory.set_total(total_mb)
        self._record(f"RAM set to {total_mb} MB")

    def stop_process(self, pid: int) -> Process:
        """Normal exit: the memory is released, but it is not an OOM event."""
        process = self.processes.terminate(pid)
        self._record(f"Stopped {process.name}")
        return process

    def set_protected(self, pid: int, protected: bool) -> None:
        self.processes.set_protected(pid, protected)
        name = self.processes.get_running(pid).name
        self._record(f"{name} {'protected' if protected else 'unprotected'}")

    def record_refusal(self, message: str) -> None:
        self._record(f"Refused: {message}")

    def reset(self) -> None:
        self.processes.clear()
        self.timeline.clear()
        self._record("Start")

    def load_processes(self, total_mb: int, items: list[dict]) -> None:
        """Replace the current processes. Everything is checked before any change."""
        for item in items:
            validate_process(item["name"], item["memory_mb"], item["priority"])
        needed = sum(item["memory_mb"] for item in items)
        if not isinstance(total_mb, int) or total_mb <= 0 or needed > total_mb:
            raise InsufficientMemoryError(
                f"The processes need {needed} MB but total RAM is {total_mb} MB."
            )
        self.reset()
        self.memory.set_total(total_mb)
        self.timeline.clear()
        self._record("Start")
        for item in items:
            process = self.processes.create(
                item["name"], item["memory_mb"], item["priority"], item.get("protected", False)
            )
            self._record(f"Started {process.name}")

    # ----- OOM handling ------------------------------------------------------
    def _kill_one(self, strategy_key: str, trigger: str, result: Result) -> Process | None:
        decision = decide(self.processes.running(), self.memory.total_mb, strategy_key)
        if decision.victim is None:
            return None
        before = self.memory.stats()
        victim = self.processes.terminate(decision.victim.pid, OOM_KILLED)
        after = self.memory.stats()
        event = OOMEvent(
            timestamp=datetime.now().isoformat(sep=" ", timespec="seconds"),
            victim_pid=victim.pid, victim_name=victim.name,
            recovered_mb=victim.memory_mb, strategy=decision.strategy.label,
            oom_score=decision.score, reason=decision.reason, trigger=trigger,
            before=before, after=after,
        )
        result.events.append(event)
        self._record(f"OOM killed {victim.name}")
        if self.history is not None:
            try:
                self.history.add_event(event)
            except Exception as error:  # a database problem must not stop the simulation
                result.warnings.append(f"Event could not be saved to the database: {error}")
        return victim

    def _check_possible(self, needed_total_mb: int) -> None:
        """Refuse early if even killing every eligible process would not be enough."""
        if needed_total_mb > self.memory.total_mb:
            raise InsufficientMemoryError(
                f"Impossible request: it needs {needed_total_mb} MB including protected "
                f"processes, but total RAM is {self.memory.total_mb} MB. Nothing was killed."
            )

    def _protected_mb(self) -> int:
        return sum(p.memory_mb for p in self.processes.running() if p.protected)

    def start_process(self, name: str, memory_mb: int, priority: int,
                      protected: bool = False, strategy_key: str = "linux_score",
                      auto_oom: bool = True) -> Result:
        """Start a new process, running the OOM killer first if RAM is short."""
        name = validate_process(name, memory_mb, priority)
        get_strategy(strategy_key)
        result = Result(True, "")
        if not self.memory.can_allocate(memory_mb):
            if not auto_oom:
                raise InsufficientMemoryError(
                    f"{name} needs {memory_mb} MB but only {self.memory.available_mb()} MB "
                    "is available. Automatic OOM killing is turned off."
                )
            self._check_possible(self._protected_mb() + memory_mb)
            trigger = f"Starting {name} ({memory_mb} MB)"
            while not self.memory.can_allocate(memory_mb):
                # _check_possible guarantees a victim exists while RAM is short.
                self._kill_one(strategy_key, trigger, result)
        result.process = self.processes.create(name, memory_mb, priority, protected)
        self._record(f"Started {name}")
        result.message = f"Started {name} with PID {result.process.pid}."
        if result.events:
            result.message += (
                f" The OOM killer ended {len(result.events)} process(es) and recovered "
                f"{result.recovered_mb} MB first."
            )
        return result

    def grow_process(self, pid: int, extra_mb: int, strategy_key: str = "linux_score",
                     auto_oom: bool = True) -> Result:
        """A running process asks for more memory (for example, a memory leak)."""
        validate_memory(extra_mb)
        get_strategy(strategy_key)
        process = self.processes.get_running(pid)
        result = Result(True, "", process=process)
        if not self.memory.can_allocate(extra_mb):
            if not auto_oom:
                raise InsufficientMemoryError(
                    f"{process.name} asked for {extra_mb} MB more but only "
                    f"{self.memory.available_mb()} MB is available. "
                    "Automatic OOM killing is turned off."
                )
            others_protected = sum(
                p.memory_mb for p in self.processes.running() if p.protected and p.pid != pid
            )
            self._check_possible(others_protected + process.memory_mb + extra_mb)
            trigger = f"{process.name} requested {extra_mb} MB more"
            while not self.memory.can_allocate(extra_mb):
                victim = self._kill_one(strategy_key, trigger, result)
                if victim.pid == pid:
                    result.success = False
                    result.message = (
                        f"{process.name} was itself chosen by the OOM killer, "
                        "so its request was cancelled."
                    )
                    return result
        process.memory_mb += extra_mb
        self._record(f"{process.name} grew by {extra_mb} MB")
        result.message = f"{process.name} now uses {process.memory_mb} MB."
        if result.events:
            result.message += f" The OOM killer recovered {result.recovered_mb} MB first."
        return result

    def trigger_oom(self, strategy_key: str = "linux_score") -> Result:
        """Manually kill one victim (like a forced OOM)."""
        result = Result(True, "")
        victim = self._kill_one(strategy_key, "Manual trigger", result)
        if victim is None:
            if not self.processes.running():
                raise SimulatorError("No eligible victim: nothing is running.")
            raise SimulatorError("No eligible victim: every running process is protected.")
        result.message = f"Killed {victim.name} and recovered {victim.memory_mb} MB."
        return result

    def has_eligible_victim(self) -> bool:
        return bool(eligible_processes(self.processes.running()))
