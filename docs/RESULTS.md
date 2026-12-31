# Real System Results

Measured on Ubuntu 26.04 (VirtualBox), kernel 7.0.0-31-generic, on 2026-12-31, with
`python real_system/experiment.py`. Five runs, each with two settings.
Limit 480 MB (cgroup v2), no swap, about 400 MB charged before `editor` asked for 160 MB.

## Test processes

| Process | Measured MB | Priority | adj (equal) | adj (from priority) |
|---|---|---|---|---|
| database | 148 | 9 | 200 | 280 |
| browser | 98 | 6 | 200 | 520 |
| encoder | 98 | 2 | 200 | 840 |
| backup | 38 | 1 | 200 | 920 |
| editor | 8 | 5 | 200 | 600 |

## Who Linux really killed (in order)

| Run | Equal oom_score_adj | oom_score_adj from priority |
|---|---|---|
| 1 (17:07) | database, browser | encoder, backup |
| 2 (17:11) | database, browser | encoder, backup |
| 3 (17:12:07) | database | encoder, backup, editor |
| 4 (17:12:20) | database, encoder | encoder, backup |
| 5 (17:43) | database, browser | encoder, backup |

## Simulator prediction against Linux

| Setting | Strategy | Predicted | First victim matched | All victims matched |
|---|---|---|---|---|
| Equal | Highest Memory | database | 5 of 5 | 1 of 5 |
| Equal | Priority | backup, encoder | 0 of 5 | 0 of 5 |
| Equal | Linux-Inspired | encoder | 0 of 5 | 0 of 5 |
| From priority | Highest Memory | database | 0 of 5 | 0 of 5 |
| From priority | Priority | backup, encoder | 0 of 5 | 4 of 5 (order reversed) |
| From priority | Linux-Inspired | encoder | 5 of 5 | 0 of 5 |

## Explaining the differences

1. **The kernel does not know our priority.** With equal `oom_score_adj` it killed the
   largest process first, like the Highest Memory strategy.
2. **`oom_score_adj` changes the decision.** With it, the first victim was the one the
   Linux-Inspired strategy predicted.
3. **`/proc/<pid>/oom_score` did not give the order inside the limit.** backup showed the
   highest value (1282) but encoder died first. In a cgroup OOM the kernel scales
   `oom_score_adj` by the cgroup limit (480 MB), not by all RAM:
   encoder is about 98 + 0.84 x 480 = 501, backup about 38 + 0.92 x 480 = 480.
4. **Linux often killed more processes than needed.** Killing database (148 MB) should
   have covered the 80 MB shortage. The kernel log shows the next OOM a few to some tens
   of milliseconds later, with usage still at the limit. Our likely explanation is that
   the first victim's memory had not been fully released yet. The log supports this but
   does not prove it. The simulator releases memory instantly, so it cannot show this.
5. **Results vary between runs**, while the simulator is deterministic.

## Limits of this experiment

Small Python test programs, a 480 MB cgroup limit, no swap, one virtual machine and
five runs. It does not show how a whole system behaves when all RAM is exhausted.

## Raw report

real_system/results/report_20261231_174328.md is run 5. Runs 1-4 were recorded from the terminal output; their report files are not in this repository.
