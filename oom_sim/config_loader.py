"""Load a sample process configuration from a JSON file."""

import json
from pathlib import Path

from .errors import SimulatorError

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "config" / "sample_processes.json"


def load_config(path: Path = SAMPLE_PATH) -> tuple[int, list[dict]]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        total_mb = data["total_ram_mb"]
        processes = data["processes"]
        for item in processes:
            item["name"], item["memory_mb"], item["priority"]  # required keys
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SimulatorError(f"Could not read configuration {path}: {error}") from error
    return total_mb, processes
