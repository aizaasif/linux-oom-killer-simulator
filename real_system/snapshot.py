"""Collect a real workload from this Ubuntu system (read-only, from /proc).

Run from the project folder:   python real_system/snapshot.py
Upload the CSV it writes in the dashboard: Time Simulation -> Upload a file.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from oom_sim.workload import CSV_COLUMNS  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"


def read_status(pid: str) -> dict:
    fields = {}
    for line in Path(f"/proc/{pid}/status").read_text(errors="replace").splitlines():
        key, _, value = line.partition(":")
        fields[key] = value.strip()
    return fields


def kb(fields: dict, key: str) -> int:
    return int(fields.get(key, "0 kB").split()[0])


def priority_from_adj(adj: int) -> int:
    """Our own mapping: a higher oom_score_adj means a less important process."""
    return max(1, min(10, 5 - round(adj / 100)))


def read_processes(proc: Path = Path("/proc")) -> list[dict]:
    rows = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            status = read_status(entry.name)
            rss_mb = kb(status, "VmRSS") // 1024
            if rss_mb < 1:
                continue  # kernel threads and tiny processes
            rows.append({
                "pid": int(entry.name), "name": status.get("Name", "unknown")[:40],
                "rss_mb": rss_mb,
                "oom_score": int((entry / "oom_score").read_text()),
                "oom_score_adj": int((entry / "oom_score_adj").read_text()),
            })
        except (OSError, ValueError):
            continue  # the process ended while we were reading it
    return rows


def main(top: int = 15) -> None:
    rows = sorted(read_processes(), key=lambda r: r["rss_mb"], reverse=True)[:top]
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "snapshot_details.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with open(RESULTS / "snapshot_workload.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(CSV_COLUMNS)
        for row in rows:
            adj = row["oom_score_adj"]
            writer.writerow([0, row["name"], row["rss_mb"], priority_from_adj(adj),
                             adj <= -900, 10, 0])
    total = sum(r["rss_mb"] for r in rows)
    print(f"Saved the {len(rows)} largest processes ({total} MB) in {RESULTS}")


if __name__ == "__main__":
    main()
