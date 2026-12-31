# Viva Guide

**1. What is an OOM condition?**
A program needs memory but the system cannot provide it, even after trying to free
some (for example by dropping caches or using swap).

**2. What does the Linux OOM killer do?**
It chooses a process and kills it to free memory, so the rest of the system can continue.

**3. How does real Linux choose?**
It calculates a "badness" value mainly from how much memory a process uses (resident
memory, swap and page tables). An administrator can adjust it with
`/proc/<pid>/oom_score_adj`, from -1000 to 1000, where -1000 disables OOM killing for
that process. The current score is readable in `/proc/<pid>/oom_score`.

**4. How is this project different from real Linux?**
No real memory is used. There is no swap, virtual memory, overcommit, page cache or
cgroups. Priority is our own 1 to 10 scale. Our formula is simplified. We also refuse an
impossible request without killing anything.

**5. Explain your score.**
Memory points (share of RAM out of 1000) plus (5 - priority) x 50, at least 1.
Bigger memory and lower importance give a higher score.

**6. What does "protected" mean here?**
The process is never eligible. It is similar in idea to `oom_score_adj = -1000`.

**7. Which strategy is best?**
It depends on the goal. Highest memory frees the most at once but may kill important
work. Priority respects importance but may kill several small processes. Scoring
balances both.

**8. What is a PID?**
A unique number identifying a process. This project never reuses one.

**9. What is a PCB, and where is it here?**
A Process Control Block holds information about a process. The `Process` dataclass in
`models.py` is a very small version of it.

**10. How is used memory calculated?**
It is the sum of the memory of all running processes, so killing a process releases its
memory automatically.

**11. Why does comparison use copies?**
`copy.deepcopy` gives each strategy the same starting state, and the real simulation
is not changed.

**12. Why SQLite?**
It is a small database stored in one file, built into Python, with no server.
Queries use `?` placeholders to prevent SQL injection.

**13. Which design pattern do the strategies use?**
The Strategy pattern: one common interface and three interchangeable classes.

**14. How was it tested?**
With pytest: core logic, database, comparison, and the dashboard through Streamlit's
`AppTest`.

**15. What are possible future improvements?**
Simulate swap space, memory limits per group (like cgroups), and automatic process
arrival over time.

## Code reading order

`models.py` → `process_manager.py` → `memory_manager.py` → `strategies.py` →
`decision_engine.py` → `simulation.py` → `comparison.py` → `database.py` → `dashboard/`
