"""Entry point. Run with:  streamlit run app.py"""

import streamlit as st

from dashboard import components as ui
from dashboard.time_tab import time_tab

st.set_page_config(page_title="Linux OOM Killer Simulator", layout="wide")


def main() -> None:
    try:
        ui.init_state()
    except Exception as error:
        st.error(f"Could not start the simulator (check the data folder): {error}")
        st.stop()

    st.title("Linux OOM Killer Simulator")
    st.caption("Educational Operating Systems project. No real processes are harmed.")
    ui.sidebar()
    # The container always exists, so messages appearing or disappearing do not
    # move the tabs (which would send the user back to the first tab).
    with st.container():
        ui.show_messages()

    tabs = st.tabs(["Overview", "Processes", "Simulation", "Strategy Comparison",
                    "Time Simulation", "Event History", "How it works"])
    views = [ui.overview, ui.processes_tab, ui.simulation_tab, ui.comparison_tab,
             time_tab, ui.history_tab, ui.help_tab]
    for tab, view in zip(tabs, views):
        with tab:
            view()


main()
