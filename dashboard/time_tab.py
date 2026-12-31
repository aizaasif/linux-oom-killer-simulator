"""The "Time Simulation" tab: run a whole workload tick by tick with all strategies."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from oom_sim.errors import SimulatorError
from oom_sim.strategies import STRATEGIES
from oom_sim.timed import IMPORTANT_PRIORITY, compare_workload
from oom_sim.workload import parse_csv, parse_json, random_workload, to_csv

from .charts import PALETTE

WORKLOAD_DIR = Path(__file__).resolve().parent.parent / "workloads"
MAX_FILE_BYTES = 200_000
METRIC_LABELS = {
    "strategy": "Strategy", "jobs": "Jobs", "completed": "Completed",
    "completion_percent": "Completed (%)", "killed": "Killed",
    "important_killed": "Important killed", "priority_lost": "Priority lost",
    "wasted_ticks": "Wasted ticks", "rejected": "Rejected",
    "growth_refused": "Growth refused", "average_utilization": "Average RAM used (%)",
    "unfinished": "Unfinished",
}


def _choose_workload():
    source = st.radio("Workload source", ["Included file", "Upload a file", "Random (seeded)"],
                      horizontal=True, key="wl_source")
    if source == "Included file":
        files = sorted(WORKLOAD_DIR.glob("*.json"))
        if not files:
            raise SimulatorError("No files found in the workloads folder.")
        name = st.selectbox("File", [f.name for f in files], key="wl_file")
        return parse_json((WORKLOAD_DIR / name).read_text(encoding="utf-8"))
    if source == "Upload a file":
        upload = st.file_uploader("JSON or CSV workload", type=["json", "csv"], key="wl_upload")
        total = st.number_input("Total RAM for a CSV file (MB)", 1, 1_048_576, 4096,
                                key="wl_csv_ram")
        if upload is None:
            st.caption("CSV columns: arrival, name, memory_mb, priority, protected, "
                       "duration, growth_mb")
            return None
        if upload.size > MAX_FILE_BYTES:
            raise SimulatorError("The file is too large (limit 200 KB).")
        try:
            text = upload.getvalue().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise SimulatorError("The file is not readable text (UTF-8).") from None
        if upload.name.lower().endswith(".csv"):
            return parse_csv(text, int(total), upload.name)
        return parse_json(text, upload.name)
    first, second, third = st.columns(3)
    seed = first.number_input("Seed", 0, 999_999_999, 42, key="wl_seed")
    count = second.number_input("Number of jobs", 1, 200, 15, key="wl_count")
    total = third.number_input("Total RAM (MB)", 64, 1_048_576, 4096, key="wl_ram")
    return random_workload(int(seed), int(count), int(total))


def time_tab() -> None:
    st.write("Time moves in ticks. The same workload is run once with each strategy. "
             "This does not change the other tabs.")
    try:
        workload = _choose_workload()
        if workload is None:
            return
        runs = compare_workload(workload)
    except (SimulatorError, OSError) as error:
        st.error(str(error))
        return

    st.write(f"**{workload.name}**: {len(workload.jobs)} jobs, {workload.total_ram_mb} MB RAM")
    st.download_button("Download this workload (CSV)", to_csv(workload), "workload.csv",
                       "text/csv", key="wl_download")

    st.subheader("Metrics")
    # One column per strategy. Values are text so whole numbers stay whole.
    st.dataframe(pd.DataFrame(
        {r.metrics["strategy"]: {label: str(r.metrics[key])
                                 for key, label in METRIC_LABELS.items() if key != "strategy"}
         for r in runs}
    ))
    st.caption(f"Important = priority {IMPORTANT_PRIORITY} or higher. Wasted ticks = work "
               "lost because a process was killed. Priority lost = sum of victim priorities.")

    st.subheader("RAM use over time")
    figure = go.Figure()
    for run, colour, dash in zip(runs, PALETTE, ["solid", "dash", "dot"]):
        figure.add_trace(go.Scatter(
            x=[t["tick"] for t in run.ticks], y=[t["utilization"] for t in run.ticks],
            name=STRATEGIES[run.strategy_key].label,
            line=dict(color=colour, dash=dash, shape="hv"),
        ))
    figure.update_layout(height=360, margin=dict(t=10, b=10, l=10, r=10),
                         xaxis_title="Tick", yaxis_title="RAM used (%)", yaxis_range=[0, 105])
    st.plotly_chart(figure)

    st.subheader("State change log")
    key = st.selectbox("Strategy", list(STRATEGIES), format_func=lambda k: STRATEGIES[k].label,
                       key="wl_log_strategy")
    log = pd.DataFrame(next(r.log for r in runs if r.strategy_key == key))
    st.dataframe(log, hide_index=True)
    st.download_button("Download log (CSV)", log.to_csv(index=False), f"log_{key}.csv",
                       "text/csv", key="wl_log_download")
