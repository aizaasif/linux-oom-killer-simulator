"""The parts of the real-system scripts that do not need a memory limit."""

import sys

from oom_sim.workload import parse_csv

from .conftest import ROOT

sys.path.insert(0, str(ROOT / "real_system"))

import experiment  # noqa: E402
import snapshot  # noqa: E402

MEASURED = [{"name": n, "memory_mb": m, "priority": p} for n, m, p in [
    ("controller", 8, 10), ("database", 149, 9), ("browser", 99, 6),
    ("encoder", 99, 2), ("backup", 39, 1), ("editor", 9, 5)]]


def test_predictions_for_measured_processes():
    assert experiment.predict(MEASURED, "highest_memory") == ["database"]
    assert experiment.predict(MEASURED, "priority") == ["backup", "encoder"]
    assert experiment.predict(MEASURED, "linux_score") == ["encoder"]


def test_snapshot_reads_this_system_and_writes_a_valid_workload(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "RESULTS", tmp_path)
    snapshot.main()
    text = (tmp_path / "snapshot_workload.csv").read_text()
    assert parse_csv(text, 1_048_576).jobs


def test_priority_from_adj():
    assert [snapshot.priority_from_adj(a) for a in (-1000, 0, 200, 1000)] == [10, 5, 3, 1]


def test_report_shows_kernel_kill_order():
    result = {"variant": "priority", "killed": ["encoder", "backup"], "used_before_mb": 400,
              "measured": [dict(m, pid=i, oom_score=0, oom_score_adj=0)
                           for i, m in enumerate(MEASURED, 100)],
              "predictions": {"highest_memory": ["database"], "priority": ["backup", "encoder"],
                              "linux_score": ["encoder"]}}
    log = "Killed process 103 (python)\nKilled process 104 (python)"
    report = experiment.make_report([result], log)
    assert "encoder, then backup" in report
    assert "| Priority-Based | backup, encoder | No | Yes |" in report
    assert "| Linux-Inspired OOM Score | encoder | Yes | No |" in report
    assert "(order unknown)" in experiment.make_report([result], "")
