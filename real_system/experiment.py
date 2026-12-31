"""Compare the simulator's prediction with what the real Linux kernel does.

Run from the project folder:   python real_system/experiment.py

What it does:
  1. Starts a few small test programs of its own inside a memory limit of
     480 MB (a cgroup). The rest of your system is not limited.
  2. Reads their real memory use from /proc and asks the simulator who should die.
  3. Makes one test program ("editor") ask for more memory than is left, so the
     REAL kernel OOM killer must act, and records who was really killed.

It does this twice: with equal oom_score_adj, then with oom_score_adj set from
our priorities. No sudo is needed. Each run writes a new report in real_system/results/.
"""

import os
import platform
import re
import select
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from oom_sim.simulation import Simulator  # noqa: E402
from oom_sim.strategies import STRATEGIES  # noqa: E402

LIMIT_MB = 480
GROW_MB = 160
RESULTS = Path(__file__).resolve().parent / "results"
# name, memory to allocate (MB), priority
JOBS = [("database", 140, 9), ("browser", 90, 6), ("encoder", 90, 2),
        ("backup", 30, 1), ("editor", 0, 5)]
VARIANTS = {"default": "All test programs have the same oom_score_adj",
            "priority": "oom_score_adj is set from our priority"}


# ----- the small test program -------------------------------------------------
def hog() -> None:
    """Allocates memory when asked, one command per line on standard input."""
    blocks = []
    print("ready", flush=True)
    for line in sys.stdin:
        megabytes = int(line)
        while megabytes > 0:
            step = min(5, megabytes)
            blocks.append(b"\x01" * (step * 1024 * 1024))  # really written to RAM
            megabytes -= step
        print("done", flush=True)


# ----- helpers ----------------------------------------------------------------
def answer(child) -> str:
    """One line from a test program, or "" if it has died."""
    ready, _, _ = select.select([child.stdout], [], [], 30)
    if not ready:
        raise RuntimeError("A test program stopped responding.")
    return child.stdout.readline().strip()


def anon_mb(pid: int) -> int:
    """Private memory plus swap of a process, in MB, from /proc/<pid>/status."""
    total = 0
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(("RssAnon:", "VmSwap:")):
            total += int(line.split()[1])
    return max(1, round(total / 1024))


def memory_limit_file() -> Path:
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::"):
            return Path("/sys/fs/cgroup") / line[3:].lstrip("/") / "memory.max"
    raise RuntimeError("cgroup v2 was not found.")


def check_limit_is_active() -> None:
    value = memory_limit_file().read_text().strip()
    if value == "max" or int(value) > LIMIT_MB * 1024 * 1024:
        raise RuntimeError("The memory limit is not active, so the experiment was stopped.")


def predict(measured: list[dict], strategy_key: str) -> list[str]:
    """Give the simulator the measured processes and the same memory request."""
    sim = Simulator(LIMIT_MB)
    sim.load_processes(LIMIT_MB, [
        {"name": m["name"], "memory_mb": m["memory_mb"], "priority": m["priority"],
         "protected": m["name"] == "controller"}
        for m in measured
    ])
    editor = next(p for p in sim.processes.all() if p.name == "editor")
    result = sim.grow_process(editor.pid, GROW_MB, strategy_key)
    return [event.victim_name for event in result.events]


def used_mb_now() -> int | None:
    """What the kernel has charged to our cgroup right now."""
    try:
        return round(int(memory_limit_file().with_name("memory.current").read_text()) / 1024 / 1024)
    except (OSError, ValueError, RuntimeError):
        return None


def kill_order(result: dict, kernel_log: str) -> list[str]:
    """Victim names in the order the kernel log shows them (if it can be read)."""
    names = {str(m["pid"]): m["name"] for m in result["measured"]}
    ordered = [names[pid] for pid in re.findall(r"Killed process (\d+)", kernel_log)
               if names.get(pid) in result["killed"]]
    return ordered if len(ordered) == len(result["killed"]) else []


# ----- one run ----------------------------------------------------------------
def run_variant(variant: str) -> dict:
    base = int(Path("/proc/self/oom_score_adj").read_text())
    step = max(0, min(80, (1000 - base) // 9))
    children = {}
    try:
        for name, size, priority in JOBS:
            child = subprocess.Popen(
                [sys.executable, __file__, "--hog"], text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            )
            children[name] = child
            if answer(child) != "ready":
                raise RuntimeError(f"Could not start {name}.")
            if variant == "priority":
                Path(f"/proc/{child.pid}/oom_score_adj").write_text(str(base + (10 - priority) * step))
            if size:
                child.stdin.write(f"{size}\n")
                child.stdin.flush()
                if answer(child) != "done":
                    raise RuntimeError(f"{name} was killed too early.")

        measured = [{"name": "controller", "pid": os.getpid(), "priority": 10}]
        measured += [{"name": n, "pid": children[n].pid, "priority": p} for n, _, p in JOBS]
        for row in measured:
            row["memory_mb"] = anon_mb(row["pid"])
            row["oom_score"] = int(Path(f"/proc/{row['pid']}/oom_score").read_text())
            row["oom_score_adj"] = int(Path(f"/proc/{row['pid']}/oom_score_adj").read_text())
        predictions = {key: predict(measured, key) for key in STRATEGIES}

        used_before = used_mb_now()
        editor = children["editor"]
        editor.stdin.write(f"{GROW_MB}\n")
        editor.stdin.flush()
        answer(editor)  # "done", or "" if the editor itself was killed
        time.sleep(1)
        killed = [name for name, child in children.items() if child.poll() == -9]
        return {"variant": variant, "measured": measured, "predictions": predictions,
                "killed": killed, "used_before_mb": used_before}
    finally:
        for child in children.values():
            child.kill()
            child.wait()


# ----- report -----------------------------------------------------------------
def make_report(results: list[dict], kernel_log: str) -> str:
    lines = [
        "# Real system versus simulator", "",
        f"- Kernel: {platform.release()}",
        f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
        f"- Memory limit (cgroup): {LIMIT_MB} MB, no swap",
        f"- Request that caused OOM: editor asks for {GROW_MB} MB",
    ]
    for result in results:
        lines += ["", f"## {VARIANTS[result['variant']]}", "",
                  "| Process | Measured MB | Priority | oom_score_adj | Kernel oom_score |",
                  "|---|---|---|---|---|"]
        lines += [f"| {m['name']} | {m['memory_mb']} | {m['priority']} | "
                  f"{m['oom_score_adj']} | {m['oom_score']} |" for m in result["measured"]]
        order = kill_order(result, kernel_log)
        real = ", then ".join(order) or ", ".join(result["killed"]) or "nobody"
        if not order and len(result["killed"]) > 1:
            real += " (order unknown)"
        if result.get("used_before_mb") is not None:
            lines += ["", f"Charged to the limit before the request: {result['used_before_mb']} MB"]
        lines += ["", f"**Really killed by Linux:** {real}", "",
                  "| Strategy | Predicted victim(s), in order | Same first victim? | Same victims? |",
                  "|---|---|---|---|"]
        for key, victims in result["predictions"].items():
            first = ("Unknown" if not order else
                     "Yes" if victims[:1] == order[:1] else "No")
            same = "Yes" if set(victims) == set(result["killed"]) else "No"
            lines.append(f"| {STRATEGIES[key].label} | {', '.join(victims) or 'nobody'} "
                         f"| {first} | {same} |")
    lines += ["", "## Kernel log", "", "```", kernel_log or "(not readable without sudo)", "```", ""]
    return "\n".join(lines)


def read_kernel_log(since: float) -> str:
    try:
        output = subprocess.run(
            ["journalctl", "-k", "--no-pager", "-o", "short-precise", "--since", f"@{int(since)}"],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return "\n".join(line for line in output.splitlines()
                     if any(word in line for word in
                            ("Killed process", "oom-kill:", "memory: usage", "oom_reaper")))


def inside(variant: str, output: str) -> None:
    check_limit_is_active()
    import json
    Path(output).write_text(json.dumps(run_variant(variant)))


def main() -> None:
    import json
    RESULTS.mkdir(exist_ok=True)
    started, results = time.time(), []
    for variant in VARIANTS:
        output = RESULTS / f"{variant}.json"
        output.unlink(missing_ok=True)
        print(f"Running: {VARIANTS[variant]} ...", flush=True)
        command = [
            "systemd-run", "--user", "--scope", "--quiet", "--collect",
            "-p", f"MemoryMax={LIMIT_MB}M", "-p", "MemorySwapMax=0", "-p", "OOMPolicy=continue",
            sys.executable, __file__, "--inside", variant, str(output),
        ]
        try:
            code = subprocess.run(command, timeout=180).returncode
        except (OSError, subprocess.SubprocessError) as error:
            sys.exit(f"Could not run the experiment: {error}")
        if code != 0 or not output.exists():
            sys.exit("The experiment failed. Copy everything printed above and share it.")
        results.append(json.loads(output.read_text()))
    report = make_report(results, read_kernel_log(started))
    path = RESULTS / f"report_{time.strftime('%Y%m%d_%H%M%S')}.md"
    path.write_text(report)  # a new file each run, so old results are kept
    print(report)
    print(f"Saved: {path}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--hog"]:
        hog()
    elif sys.argv[1:2] == ["--inside"]:
        inside(sys.argv[2], sys.argv[3])
    else:
        main()
