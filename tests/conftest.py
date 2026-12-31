import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from oom_sim.config_loader import load_config  # noqa: E402
from oom_sim.database import EventDatabase  # noqa: E402
from oom_sim.simulation import Simulator  # noqa: E402


@pytest.fixture
def database(tmp_path):
    return EventDatabase(tmp_path / "test.db")


@pytest.fixture
def sim(database):
    """A simulator loaded with the sample processes (3750 of 4096 MB used)."""
    simulator = Simulator(4096, database)
    simulator.load_processes(*load_config())
    return simulator


def by_name(simulator, name):
    return next(p for p in simulator.processes.all() if p.name == name)
