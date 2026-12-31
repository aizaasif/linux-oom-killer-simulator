"""One function for each part of the dashboard."""

import pandas as pd
import streamlit as st

from oom_sim.comparison import compare_strategies
from oom_sim.config_loader import load_config
from oom_sim.database import EventDatabase
from oom_sim.errors import SimulatorError
from oom_sim.models import MAX_PRIORITY, MIN_PRIORITY
from oom_sim.process_manager import FIRST_PID, MAX_NAME_LENGTH
from oom_sim.simulation import Result, Simulator
from oom_sim.strategies import STRATEGIES, oom_score

from . import charts

MAX_RAM_MB = 1_048_576  # 1 TB, an upper limit for the input boxes


# ----- state ------------------------------------------------------------------
def init_state() -> None:
    """Create the simulator once per browser session."""
    if "simulator" not in st.session_state:
        history = EventDatabase()
        last_pid = history.max_victim_pid()
        first_pid = FIRST_PID if last_pid is None else max(FIRST_PID, last_pid + 1)
        st.session_state.simulator = Simulator(4096, history, first_pid)
        st.session_state.messages = []
        st.session_state.comparison = None


def simulator() -> Simulator:
    return st.session_state.simulator


def run_action(action) -> None:
    """Run a button callback and remember its messages for the next screen."""
    messages = []
    try:
        outcome = action()
        if isinstance(outcome, Result):
            messages.append(("success" if outcome.success else "warning", outcome.message))
            messages += [("info", f"OOM event: {e.reason}") for e in outcome.events]
            messages += [("warning", w) for w in outcome.warnings]
        elif outcome:
            messages.append(("success", outcome))
    except SimulatorError as error:
        simulator().record_refusal(str(error))
        messages.append(("error", str(error)))
    except Exception as error:  # show unexpected problems instead of crashing
        messages.append(("error", f"Unexpected error: {error}"))
    st.session_state.messages = messages
    st.session_state.comparison = None  # the process state may have changed


def show_messages() -> None:
    for kind, text in st.session_state.messages:
        getattr(st, kind)(text)
    st.session_state.messages = []


# ----- sidebar ----------------------------------------------------------------
def _load_sample():
    total_mb, items = load_config()
    simulator().load_processes(total_mb, items)
    st.session_state.total_ram = total_mb
    return "Sample processes loaded."


def _apply_ram():
    simulator().set_total_ram(int(st.session_state.total_ram))
    return f"Total RAM set to {simulator().memory.total_mb} MB."


def _reset():
    simulator().reset()
    return "All processes removed. Event history in the database is kept."


def sidebar() -> None:
    with st.sidebar:
        st.header("Simulation controls")
        st.selectbox("OOM strategy", list(STRATEGIES), index=2, key="strategy",
                     format_func=lambda key: STRATEGIES[key].label)
        st.caption(STRATEGIES[st.session_state.strategy].description)
        st.toggle("Automatic OOM killer", value=True, key="auto_oom",
                  help="When off, a request that does not fit is simply refused.")
        st.divider()
        if "total_ram" not in st.session_state:
            st.session_state.total_ram = simulator().memory.total_mb
        st.number_input("Total RAM (MB)", min_value=1, max_value=MAX_RAM_MB, step=256,
                        key="total_ram")
        st.button("Apply RAM size", on_click=run_action, args=(_apply_ram,), key="apply_ram")
        st.divider()
        st.button("Load sample processes", on_click=run_action, args=(_load_sample,),
                  key="load_sample", type="primary")
        st.button("Reset simulation", on_click=run_action, args=(_reset,), key="reset")


# ----- overview ---------------------------------------------------------------
def overview() -> None:
    sim = simulator()
    stats = sim.memory.stats()
    columns = st.columns(4)
    columns[0].metric("Total RAM", f"{stats.total_mb} MB")
    columns[1].metric("Used RAM", f"{stats.used_mb} MB")
    columns[2].metric("Available RAM", f"{stats.available_mb} MB")
    columns[3].metric("Utilization", f"{stats.utilization}%")
    st.progress(min(stats.utilization / 100, 1.0), text=f"Memory pressure: {stats.pressure}")
    running = sim.processes.running()
    st.write(f"Running processes: **{len(running)}** | Protected: "
             f"**{sum(p.protected for p in running)}**")
    if stats.pressure == "Critical":
        st.error("Critical memory pressure: the next large request may trigger the OOM killer.")
    elif stats.pressure == "High":
        st.warning("High memory pressure.")

    left, right = st.columns(2)
    with left:
        st.subheader("RAM distribution")
        st.plotly_chart(charts.ram_distribution(running, stats))
    with right:
        st.subheader("Memory utilization")
        st.plotly_chart(charts.utilization_timeline(sim.timeline))


# ----- processes --------------------------------------------------------------
def process_table() -> None:
    sim = simulator()
    rows = [{
        "PID": p.pid, "Name": p.name, "Memory (MB)": p.memory_mb, "Priority": p.priority,
        "Protected": p.protected, "Status": p.status,
        "OOM score": oom_score(p, sim.memory.total_mb) if p.is_running else None,
    } for p in sim.processes.all()]
    if not rows:
        st.info("No processes yet. Create one below or load the sample processes.")
        return
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption("Click a column heading to sort. OOM score 0 means protected.")


def _labels() -> dict[int, str]:
    """Drop-down text for every running process, built once per screen refresh."""
    return {
        p.pid: f"{p.pid} - {p.name} ({p.memory_mb} MB){' [protected]' if p.protected else ''}"
        for p in simulator().processes.running()
    }


def _create():
    state = st.session_state
    return simulator().start_process(
        state.new_name, int(state.new_memory), int(state.new_priority), state.new_protected,
        state.strategy, state.auto_oom,
    )


def processes_tab() -> None:
    st.subheader("Process table")
    process_table()

    st.subheader("Create a process")
    with st.form("create_form"):
        first, second, third = st.columns(3)
        first.text_input("Process name", key="new_name", max_chars=MAX_NAME_LENGTH)
        second.number_input("Memory (MB)", min_value=1, max_value=MAX_RAM_MB, value=256,
                            step=64, key="new_memory")
        third.slider("Priority (1 = least important, 10 = most)", MIN_PRIORITY, MAX_PRIORITY,
                     5, key="new_priority")
        st.checkbox("Protect from OOM killer", key="new_protected")
        st.form_submit_button("Create process", on_click=run_action, args=(_create,))

    running = simulator().processes.running()
    if not running:
        return
    st.subheader("Manage a running process")
    labels = _labels()
    pid = st.selectbox("Process", list(labels), format_func=labels.get, key="managed_pid")
    process = simulator().processes.get_running(pid)
    left, right = st.columns(2)

    def toggle():
        target = simulator().processes.get_running(st.session_state.managed_pid)
        simulator().set_protected(target.pid, not target.protected)
        return f"Protection {'added to' if target.protected else 'removed from'} {target.name}."

    def stop():
        stopped = simulator().stop_process(st.session_state.managed_pid)
        return f"{stopped.name} stopped and released {stopped.memory_mb} MB."

    left.button("Remove protection" if process.protected else "Protect", key="toggle",
                on_click=run_action, args=(toggle,))
    right.button("Stop process (release memory)", key="stop", on_click=run_action, args=(stop,))


# ----- simulation -------------------------------------------------------------
def _grow():
    # Read the widgets at click time, so the latest values are always used.
    state = st.session_state
    return simulator().grow_process(
        state.grow_pid, int(state.grow_mb), state.strategy, state.auto_oom
    )


def simulation_tab() -> None:
    sim = simulator()
    running = sim.processes.running()

    st.subheader("Request more memory (simulate a memory leak)")
    if running:
        labels = _labels()
        st.selectbox("Process asking for memory", list(labels), format_func=labels.get,
                     key="grow_pid")
        st.number_input("Extra memory (MB)", min_value=1, max_value=MAX_RAM_MB,
                                value=500, step=100, key="grow_mb")
        st.button("Allocate memory", key="grow", on_click=run_action, args=(_grow,))
    else:
        st.info("Start some processes first.")

    st.subheader("Force an OOM event")
    st.write("Kills one victim with the selected strategy, even if RAM is still free.")
    st.button("Trigger OOM killer now", key="trigger", on_click=run_action,
              args=(lambda: sim.trigger_oom(st.session_state.strategy),))
    if running and not sim.has_eligible_victim():
        st.warning("Every running process is protected, so there is no eligible victim.")

    st.subheader("Process table")
    process_table()


# ----- comparison -------------------------------------------------------------
def comparison_tab() -> None:
    sim = simulator()
    st.write("Each strategy works on its own copy of the current processes. "
             "Nothing is really killed and nothing is saved to history.")
    mode = st.radio("Scenario", ["Pick one victim", "Satisfy a new memory request"],
                    key="compare_mode", horizontal=True)
    request = None
    if mode == "Satisfy a new memory request":
        request = int(st.number_input("Requested memory (MB)", min_value=1,
                                      max_value=MAX_RAM_MB, value=700, step=100,
                                      key="compare_mb"))

    def compare():
        st.session_state.comparison = (mode, request, compare_strategies(sim, request))

    if st.button("Compare strategies", key="compare", type="primary"):
        compare()
    saved = st.session_state.comparison
    if not saved or saved[:2] != (mode, request):
        return
    rows = saved[2]
    table = []
    for row in rows:
        scores = [f"{e.oom_score:.2f}" for e in row.events if e.oom_score is not None]
        table.append({
            "Strategy": row.strategy,
            "First victim": row.first_victim,
            "All victims": ", ".join(e.victim_name for e in row.events) or "None",
            "OOM score": ", ".join(scores) or "Not applicable",
            "Processes killed": len(row.events),
            "Recovered (MB)": row.recovered_mb,
            "Free RAM afterwards (MB)": row.available_after_mb,
            "Request satisfied": {True: "Yes", False: "No", None: "-"}[row.request_satisfied],
        })
    st.dataframe(pd.DataFrame(table), hide_index=True)
    st.plotly_chart(charts.recovered_by_strategy(rows))
    st.subheader("Reasons")
    for row in rows:
        st.markdown(f"**{row.strategy}**")
        st.text(row.note)  # plain text: process names are never treated as formatting
    killers = [r for r in rows if r.events]
    if killers:
        fewest = min(len(r.events) for r in killers)
        names = ", ".join(r.strategy for r in killers if len(r.events) == fewest)
        st.info(f"Fewest processes killed ({fewest}): {names}. Fewer kills is not always "
                "better; it depends on how important the victims are.")


# ----- history ----------------------------------------------------------------
def _activity_log() -> None:
    st.subheader("Activity log (this session)")
    frame = pd.DataFrame(simulator().timeline)[["step", "time", "event", "used_mb", "utilization"]]
    st.dataframe(frame, hide_index=True)
    st.download_button("Download activity log", frame.to_csv(index=False),
                       "activity_log.csv", "text/csv")
    st.subheader("Saved OOM events")


def history_tab() -> None:
    _activity_log()
    history = simulator().history
    try:
        events = history.get_events()
    except Exception as error:
        st.error(f"Could not read the history database: {error}")
        return
    if not events:
        st.info("No OOM events recorded yet.")
        return
    frame = pd.DataFrame(events).rename(columns={
        "event_id": "Event ID", "timestamp": "Timestamp", "victim_pid": "Victim PID",
        "victim_name": "Victim name", "recovered_mb": "Recovered (MB)",
        "strategy": "Strategy", "oom_score": "OOM score", "reason": "Decision reason",
        "trigger_cause": "Trigger", "total_mb": "Total (MB)",
        "used_before_mb": "Used before (MB)", "available_before_mb": "Free before (MB)",
        "utilization_before": "Util. before (%)", "used_after_mb": "Used after (MB)",
        "available_after_mb": "Free after (MB)", "utilization_after": "Util. after (%)",
    })
    st.write(f"**{len(frame)}** event(s), newest first. Scroll sideways to see all columns.")
    st.dataframe(frame, hide_index=True)
    st.download_button("Download history as CSV", frame.to_csv(index=False),
                       "oom_history.csv", "text/csv")
    confirmed = st.checkbox("I want to permanently delete the history", key="confirm_clear")

    def clear():
        history.clear()
        st.session_state.confirm_clear = False
        return "Event history cleared."

    st.button("Clear history", key="clear_history", disabled=not confirmed,
              on_click=run_action, args=(clear,))


# ----- help -------------------------------------------------------------------
def help_tab() -> None:
    st.warning("This is an educational simulation. It is not the real Linux kernel OOM "
               "killer, and it never touches real processes on your computer.")
    st.subheader("Priority scale")
    st.write("1 = least important (killed first). 10 = most important. "
             "Protected processes are never killed.")
    st.subheader("Strategies")
    for strategy in STRATEGIES.values():
        st.markdown(f"**{strategy.label}**")
        st.write(strategy.description)
    st.subheader("OOM flow")
    st.code("request memory -> does it fit? --yes--> allocate\n"
            "                      |\n"
            "                      no\n"
            "                      v\n"
            "  possible after killing all unprotected? --no--> refuse, kill nothing\n"
            "                      | yes\n"
            "                      v\n"
            "  choose victim -> kill -> recover memory -> log -> check again", language=None)
