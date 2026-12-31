"""Workloads: a list of jobs that arrive over discrete time units (ticks).

Inputs come from a JSON file, a CSV file or a seeded random generator.
"""

import csv
import io
import json
import random
from dataclasses import dataclass

from .errors import SimulatorError
from .process_manager import validate_process

MAX_JOBS = 200
MAX_TICK = 1000
MAX_MB = 1_048_576
CSV_COLUMNS = ["arrival", "name", "memory_mb", "priority", "protected", "duration", "growth_mb"]


@dataclass(frozen=True)
class Job:
    arrival: int       # tick at which the job asks to start
    name: str
    memory_mb: int     # memory needed at start
    priority: int      # 1 (least important) to 10
    protected: bool
    duration: int      # ticks of running needed to finish
    growth_mb: int     # extra memory requested every tick (0 = no growth)


@dataclass(frozen=True)
class Workload:
    name: str
    total_ram_mb: int
    jobs: tuple[Job, ...]


def _whole(value, field: str, low: int, high: int, where: str) -> int:
    """Accept 5 or "5" (CSV), but not 5.5, True, "abc" or nothing."""
    if isinstance(value, str):
        text = value.strip()
        value = int(text) if text.isascii() and text.isdigit() and len(text) <= 9 else None
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise SimulatorError(f"{where}: '{field}' must be a whole number from {low} to {high}.")
    return value


def _flag(value, where: str) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "yes", "1"):
        return True
    if text in ("false", "no", "0", ""):
        return False
    raise SimulatorError(f"{where}: 'protected' must be true or false.")


def _make_job(item, number: int) -> Job:
    where = f"Job {number}"
    if not isinstance(item, dict):
        raise SimulatorError(f"{where}: must be an object with named fields.")
    for field in ("arrival", "name", "memory_mb", "priority", "duration"):
        if item.get(field) in (None, ""):
            raise SimulatorError(f"{where}: '{field}' is missing.")
    memory = _whole(item["memory_mb"], "memory_mb", 1, MAX_MB, where)
    priority = _whole(item["priority"], "priority", 1, 10, where)
    try:
        name = validate_process(item["name"], memory, priority)
    except SimulatorError as error:
        raise SimulatorError(f"{where}: {error}") from None
    return Job(
        _whole(item["arrival"], "arrival", 0, MAX_TICK, where), name, memory, priority,
        _flag(item.get("protected", False), where),
        _whole(item["duration"], "duration", 1, MAX_TICK, where),
        _whole(item.get("growth_mb") or 0, "growth_mb", 0, MAX_MB, where),
    )


def build_workload(name: str, total_ram_mb, items) -> Workload:
    total = _whole(total_ram_mb, "total_ram_mb", 1, MAX_MB, "Workload")
    if not isinstance(items, list) or not items:
        raise SimulatorError("The workload has no jobs.")
    if len(items) > MAX_JOBS:
        raise SimulatorError(f"A workload can have at most {MAX_JOBS} jobs.")
    return Workload(str(name), total, tuple(_make_job(x, i) for i, x in enumerate(items, 1)))


def parse_json(text: str, name: str = "JSON file") -> Workload:
    try:
        data = json.loads(text)
        total, items = data["total_ram_mb"], data["jobs"]
    except (ValueError, KeyError, TypeError, RecursionError):
        raise SimulatorError(
            'Invalid JSON workload. Expected {"total_ram_mb": ..., "jobs": [...]}.'
        ) from None
    return build_workload(data.get("name", name), total, items)


def parse_csv(text: str, total_ram_mb: int, name: str = "CSV file") -> Workload:
    try:
        reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), strict=True)
        columns = reader.fieldnames or []
        rows = list(reader)
    except csv.Error as error:
        raise SimulatorError(f"Invalid CSV file: {error}") from None
    missing = [c for c in ("arrival", "name", "memory_mb", "priority", "duration")
               if c not in columns]
    if missing:
        raise SimulatorError(f"CSV is missing column(s): {', '.join(missing)}.")
    return build_workload(name, total_ram_mb, rows)


def to_csv(workload: Workload) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for job in workload.jobs:
        writer.writerow([getattr(job, column) for column in CSV_COLUMNS])
    return output.getvalue()


def random_workload(seed: int, job_count: int = 15, total_ram_mb: int = 4096) -> Workload:
    """The same seed, job count and RAM size always give the same workload."""
    seed = _whole(seed, "seed", 0, 999_999_999, "Generator")
    job_count = _whole(job_count, "job_count", 1, MAX_JOBS, "Generator")
    total = _whole(total_ram_mb, "total_ram_mb", 64, MAX_MB, "Generator")
    rng = random.Random(seed)  # private generator: nothing else can disturb it
    items, arrival = [], 0
    for number in range(1, job_count + 1):
        arrival += rng.randint(0, 2)
        items.append({
            "arrival": min(arrival, MAX_TICK),
            "name": f"job-{number}",
            "memory_mb": rng.randint(total // 20, total // 4),
            "priority": rng.randint(1, 10),
            "protected": rng.random() < 0.1,
            "duration": rng.randint(3, 15),
            "growth_mb": rng.randint(total // 100, total // 40) if rng.random() < 0.2 else 0,
        })
    return build_workload(f"Random (seed {seed})", total, items)
