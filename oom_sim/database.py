"""SQLite storage for OOM event history."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "oom_history.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS oom_events (
    event_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp           TEXT    NOT NULL,
    victim_pid          INTEGER NOT NULL,
    victim_name         TEXT    NOT NULL,
    recovered_mb        INTEGER NOT NULL,
    strategy            TEXT    NOT NULL,
    oom_score           REAL,
    reason              TEXT    NOT NULL,
    trigger_cause       TEXT    NOT NULL,
    total_mb            INTEGER NOT NULL,
    used_before_mb      INTEGER NOT NULL,
    available_before_mb INTEGER NOT NULL,
    utilization_before  REAL    NOT NULL,
    used_after_mb       INTEGER NOT NULL,
    available_after_mb  INTEGER NOT NULL,
    utilization_after   REAL    NOT NULL
)
"""


class EventDatabase:
    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path or os.environ.get("OOM_SIM_DB") or DEFAULT_DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._execute(SCHEMA)

    def _execute(self, sql: str, params: tuple = ()) -> list[dict]:
        """Open, run one statement, commit and always close."""
        with closing(sqlite3.connect(self.path, timeout=10)) as connection:
            connection.row_factory = sqlite3.Row
            with connection:  # commits, or rolls back on error
                return [dict(row) for row in connection.execute(sql, params).fetchall()]

    def add_event(self, event) -> None:
        # "?" placeholders protect against SQL injection through process names.
        self._execute(
            """INSERT INTO oom_events (timestamp, victim_pid, victim_name, recovered_mb,
                   strategy, oom_score, reason, trigger_cause, total_mb, used_before_mb,
                   available_before_mb, utilization_before, used_after_mb,
                   available_after_mb, utilization_after)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (event.timestamp, event.victim_pid, event.victim_name, event.recovered_mb,
             event.strategy, event.oom_score, event.reason, event.trigger,
             event.before.total_mb, event.before.used_mb, event.before.available_mb,
             event.before.utilization, event.after.used_mb, event.after.available_mb,
             event.after.utilization),
        )

    def get_events(self) -> list[dict]:
        """Newest first."""
        return self._execute("SELECT * FROM oom_events ORDER BY event_id DESC")

    def max_victim_pid(self) -> int | None:
        return self._execute("SELECT MAX(victim_pid) AS pid FROM oom_events")[0]["pid"]

    def clear(self) -> None:
        self._execute("DELETE FROM oom_events")
