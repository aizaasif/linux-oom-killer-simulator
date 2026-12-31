# Linux OOM Killer Simulator

An interactive Operating Systems project that shows what can happen when processes
compete for limited RAM and an Out Of Memory (OOM) killer must choose a victim.

> **Educational simulation only.** It is not the Linux kernel's real OOM algorithm,
> and it never starts, stops or inspects real processes on your computer.

## Problem statement

RAM is **limited**. Running processes **compete** for it. When a request cannot be met,
the OS **OOM killer decides** which process to kill. A wrong choice can destroy important
work, kill more processes than needed, or leave the system still short of memory.

This matters in real systems: servers, containers and desktops can lose a database or a
user's work to one memory leak.

**Course reference:** _add the course book chapter here before submission._

## Architecture

```mermaid
flowchart TD
    UI[Streamlit dashboard] --> SIM[Simulation engine]
    UI --> TIME[Discrete-time simulation]
    UI --> CMP[Strategy comparison]
    IN[File or seeded random workload] --> TIME
    TIME --> SIM
    CMP --> SIM
    SIM --> DEC[Decision engine] --> STR[3 strategies]
    SIM --> MEM[Memory manager] --> PROC[Process manager]
    SIM --> DB[(SQLite history)]
    REAL[Ubuntu experiment: /proc and cgroup] --> SIM
```

## Results

On a real Ubuntu 26.04 VM (5 runs), the first process Linux killed matched **Highest
Memory** when all `oom_score_adj` values were equal, and matched the **Linux-Inspired**
score when they were set from priority. Linux often killed more processes than the
simulator predicted. Full tables and explanation: [docs/RESULTS.md](docs/RESULTS.md).

## Screenshots

![Overview](docs/screenshots/overview.png)
![Strategy comparison](docs/screenshots/comparison.png)
![Time simulation](docs/screenshots/time_simulation.png)

## Limitations

- Educational model, not the kernel's algorithm.
- No swap, virtual memory or page cache in the simulator; memory is released instantly.
- A killed job is not restarted.
- The real-system test is small: a 480 MB cgroup limit on one virtual machine.
- The dashboard has no login and is meant to run locally.

## 1. Install on Ubuntu (VirtualBox)

Tested on Ubuntu 24.04 and 26.04. Python 3.10 or newer is needed. Internet access is needed once.

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip unzip

unzip linux-oom-killer-simulator.zip
cd linux-oom-killer-simulator

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Create the virtual environment in your home folder, **not** in a VirtualBox shared
folder (`/media/sf_...`), because shared folders do not allow the links it needs.

## 2. Run

```bash
source .venv/bin/activate
python setup_database.py     # optional: the app also creates the database itself
streamlit run app.py         # or: ./run.sh
```

Open <http://localhost:8501> in the browser **inside the virtual machine**.
Press `Ctrl+C` in the terminal to stop.

To open it from the host computer instead, add a VirtualBox NAT port-forwarding rule
(host 8501 to guest 8501) and run `streamlit run app.py --server.address 0.0.0.0`.
This also makes the app reachable by others who can reach the VM, and it has no login.

## 3. Run the tests

```bash
source .venv/bin/activate
python -m pytest -v
```

## 4. Five-minute demonstration

1. Click **Load sample processes**. RAM is 3750 of 4096 MB (91.55%, Critical).
2. **Strategy Comparison**: choose *Satisfy a new memory request*, keep 700 MB, compare.

   | Strategy | Victims | Recovered |
   |---|---|---|
   | Highest memory | firefox | 1200 MB |
   | Priority | backup-job, then video-encoder | 1000 MB |
   | Linux-inspired | video-encoder | 800 MB |

3. **Processes**: create `game`, 700 MB. The OOM killer runs first, then `game` starts.
4. **Event History**: show the saved event with before and after statistics.
5. Load the samples again, turn **Automatic OOM killer** off, and repeat step 3 to see
   the request refused.
6. Turn it on and ask for 4000 MB. It is refused and nothing is killed, because the
   protected processes make it impossible.

## Time simulation, inputs and bad cases

The **Time Simulation** tab runs one workload tick by tick with all three strategies.
Inside each tick: finished jobs leave, then running jobs that leak ask for more memory,
then new jobs arrive. Each state change is logged with its tick.

States: NEW -> RUNNING or REJECTED; RUNNING -> FINISHED or OOM-KILLED.
A killed job is not restarted.

Inputs: an included file (`workloads/`), an uploaded JSON or CSV file, or a random
workload from a seed. The same seed, job count and RAM give the same result.

CSV columns: `arrival,name,memory_mb,priority,protected,duration,growth_mb`

Metrics: completed jobs, kills, important kills (priority 8 or higher), priority lost,
wasted ticks, rejected jobs, refused growth, average RAM use, unfinished jobs.

| Bad case file | What goes wrong | Why |
|---|---|---|
| `bad_case_highest_memory.json` | Highest Memory kills the database (priority 10) | It looks only at size |
| `bad_case_priority.json` | Priority kills 5 workers; the others kill 1 process | It ignores how little each kill frees |
| `bad_case_linux_score.json` | Score kills payroll (priority 8), though a small cache was enough. Highest Memory does too | Large size outweighs the priority adjustment |

## Real system comparison (Ubuntu)

```bash
python real_system/snapshot.py     # read-only: real processes from /proc
python real_system/experiment.py   # real kernel OOM inside a 480 MB limit
```

`experiment.py` needs cgroup v2 and `systemd-run`, but no sudo. It only kills its own
test programs. The report is saved in `real_system/results/report_<date>_<time>.md`.

## 5. Rules of the simulation

**Priority:** 1 = least important (killed first), 10 = most important.
This is *not* the Linux nice value, where a lower number means higher priority.

**Protected** processes are never killed.

| Strategy | Victim | Tie-breakers |
|---|---|---|
| Highest Memory Usage | most memory | lower priority, then newest PID |
| Priority-Based | lowest priority number | more memory, then newest PID |
| Linux-Inspired Score | highest score | more memory, lower priority, newest PID |

**Score** = max(1, memory / total RAM x 1000 + (5 - priority) x 50).
A protected process shows 0.

Example: video-encoder, 800 MB of 4096 MB, priority 2:
195.31 + 150 = **345.31**.

**When does OOM happen?** When a request is larger than the available RAM. Victims are
killed one at a time until the request fits. If it could not fit even after killing all
unprotected processes, it is refused and nothing is killed (a deliberate simplification).

**Memory pressure:** Normal below 75%, High from 75%, Critical from 90%.
Pressure is a warning; it does not kill anything by itself.

## 6. Project structure

| Path | Module |
|---|---|
| `app.py` | Entry point |
| `oom_sim/models.py`, `process_manager.py` | Process management |
| `oom_sim/memory_manager.py` | Memory management |
| `oom_sim/decision_engine.py` | OOM decision engine |
| `oom_sim/strategies.py` | Selection strategies |
| `oom_sim/simulation.py` | Simulation engine |
| `oom_sim/comparison.py` | Strategy comparison |
| `oom_sim/workload.py` | File and seeded random inputs |
| `oom_sim/timed.py`, `workloads/` | Discrete-time simulation, metrics, bad cases |
| `oom_sim/database.py`, `setup_database.py` | SQLite history (table schema) |
| `oom_sim/config_loader.py`, `config/` | Sample configuration |
| `dashboard/` | Dashboard components and charts |
| `tests/` | Automated tests |
| `docs/VIVA_GUIDE.md` | Viva questions and answers |

## 7. Data storage

OOM events are saved in `data/oom_history.db` and remain after restarting.
The process list and RAM size are kept in memory only, so refreshing the browser page
starts a new, empty simulation. All sessions share the same event history.

To edit the sample scenario, change `config/sample_processes.json`.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `ensurepip is not available` | `sudo apt install python3-venv` |
| `externally-managed-environment` | Activate the virtual environment before `pip` |
| `streamlit: command not found` | `source .venv/bin/activate` |
| Port 8501 is busy | `streamlit run app.py --server.port 8502` |
| `Permission denied` for `./run.sh` | `bash run.sh` |
