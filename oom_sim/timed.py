"""Discrete-time simulation of a workload, with a log of every state change.

Process states:
    NEW --arrives, fits or OOM makes room--> RUNNING --duration over--> FINISHED
    NEW --cannot fit--> REJECTED          RUNNING --OOM killer--> OOM-KILLED

Order inside one tick: (1) finished jobs leave, (2) running jobs that leak ask
for more memory, (3) new jobs arrive. A job that runs during a tick earns one
tick of work. A killed job is not restarted.
"""

from dataclasses import dataclass, field

from .errors import InsufficientMemoryError
from .simulation import Simulator
from .strategies import STRATEGIES
from .workload import MAX_TICK, Job, Workload

IMPORTANT_PRIORITY = 8  # priority 8-10 counts as important


@dataclass
class TimedRun:
    strategy_key: str
    log: list[dict] = field(default_factory=list)
    ticks: list[dict] = field(default_factory=list)  # memory use at the end of each tick
    metrics: dict = field(default_factory=dict)


def run_workload(workload: Workload, strategy_key: str) -> TimedRun:
    strategy = STRATEGIES[strategy_key]
    sim = Simulator(workload.total_ram_mb)
    run = TimedRun(strategy_key)
    waiting = sorted(workload.jobs, key=lambda j: j.arrival)  # stable: file order kept
    active: dict[int, list] = {}  # pid -> [job, ticks of work done]
    killed: list[tuple[Job, int]] = []
    finished = rejected = refused = 0
    tick = 0

    def log(pid, name, old, new, detail):
        run.log.append({
            "tick": tick, "pid": pid, "process": name, "from": old, "to": new,
            "used_mb": sim.memory.used_mb(), "detail": detail,
        })

    def record_kills(events):
        for event in events:
            job, done = active.pop(event.victim_pid)
            killed.append((job, done))
            log(event.victim_pid, event.victim_name, "RUNNING", "OOM-KILLED", event.reason)
            run.log[-1]["used_mb"] = event.after.used_mb

    while (waiting or active) and tick <= MAX_TICK:
        # 1. jobs that have done all their work leave
        for pid in [p for p, (job, done) in active.items() if done >= job.duration]:
            job, _ = active.pop(pid)
            sim.stop_process(pid)
            finished += 1
            log(pid, job.name, "RUNNING", "FINISHED", f"Released its memory after {job.duration} ticks")

        # 2. leaking jobs ask for more memory
        for pid in list(active):
            if pid not in active or not active[pid][0].growth_mb:
                continue
            job = active[pid][0]
            try:
                result = sim.grow_process(pid, job.growth_mb, strategy_key)
            except InsufficientMemoryError as error:
                refused += 1
                log(pid, job.name, "RUNNING", "RUNNING", f"Growth refused: {error}")
                continue
            record_kills(result.events)
            if result.success:
                log(pid, job.name, "RUNNING", "RUNNING",
                    f"Grew by {job.growth_mb} MB to {result.process.memory_mb} MB")

        # 3. new jobs arrive
        while waiting and waiting[0].arrival <= tick:
            job = waiting.pop(0)
            try:
                result = sim.start_process(
                    job.name, job.memory_mb, job.priority, job.protected, strategy_key
                )
            except InsufficientMemoryError as error:
                rejected += 1
                log(None, job.name, "NEW", "REJECTED", str(error))
                continue
            record_kills(result.events)
            active[result.process.pid] = [job, 0]
            log(result.process.pid, job.name, "NEW", "RUNNING",
                f"Allocated {job.memory_mb} MB")

        stats = sim.memory.stats()
        run.ticks.append({"tick": tick, "used_mb": stats.used_mb,
                          "utilization": stats.utilization, "running": len(active)})
        for entry in active.values():
            entry[1] += 1
        tick += 1

    total_jobs = len(workload.jobs)
    run.metrics = {
        "strategy": strategy.label,
        "jobs": total_jobs,
        "completed": finished,
        "completion_percent": round(finished * 100 / total_jobs, 1),
        "killed": len(killed),
        "important_killed": sum(j.priority >= IMPORTANT_PRIORITY for j, _ in killed),
        "priority_lost": sum(j.priority for j, _ in killed),
        "wasted_ticks": sum(done for _, done in killed),
        "rejected": rejected,
        "growth_refused": refused,
        "average_utilization": round(
            sum(t["utilization"] for t in run.ticks) / len(run.ticks), 1),
        "unfinished": len(active) + len(waiting),
    }
    return run


def compare_workload(workload: Workload) -> list[TimedRun]:
    return [run_workload(workload, key) for key in STRATEGIES]
