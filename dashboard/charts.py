"""Plotly charts."""

import plotly.graph_objects as go

from oom_sim.memory_manager import CRITICAL_PRESSURE_PERCENT, HIGH_PRESSURE_PERCENT

# Colour-blind friendly palette; a PID always keeps the same colour.
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#8C6BB1", "#B5A400"]
FREE_COLOUR = "#D9DDE3"


def ram_distribution(running, stats) -> go.Figure:
    labels = [f"{p.name} ({p.pid})" for p in running] + ["Free RAM"]
    values = [p.memory_mb for p in running] + [stats.available_mb]
    colours = [PALETTE[p.pid % len(PALETTE)] for p in running] + [FREE_COLOUR]
    figure = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.55, sort=False,
        marker=dict(colors=colours), textinfo="percent",
        hovertemplate="%{label}<br>%{value} MB (%{percent})<extra></extra>",
    ))
    figure.update_layout(height=380, margin=dict(t=10, b=10, l=10, r=10))
    return figure


def utilization_timeline(timeline) -> go.Figure:
    figure = go.Figure(go.Scatter(
        x=[t["step"] for t in timeline], y=[t["utilization"] for t in timeline],
        mode="lines+markers", line=dict(color=PALETTE[0], shape="hv"),
        customdata=[[t["event"], t["used_mb"]] for t in timeline],
        hovertemplate="%{customdata[0]}<br>%{y}% (%{customdata[1]} MB)<extra></extra>",
    ))
    figure.add_hline(y=HIGH_PRESSURE_PERCENT, line_dash="dot", line_color="#E69F00",
                     annotation_text="High")
    figure.add_hline(y=CRITICAL_PRESSURE_PERCENT, line_dash="dot", line_color="#D55E00",
                     annotation_text="Critical")
    figure.update_layout(height=380, margin=dict(t=10, b=10, l=10, r=10),
                         xaxis_title="Simulation step", yaxis_title="RAM used (%)",
                         yaxis_range=[0, 105])
    return figure


def recovered_by_strategy(rows) -> go.Figure:
    figure = go.Figure(go.Bar(
        x=[r.strategy for r in rows], y=[r.recovered_mb for r in rows],
        text=[f"{r.recovered_mb} MB" for r in rows], textposition="auto",
        marker_color=PALETTE[:3],
    ))
    figure.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10),
                         yaxis_title="Memory recovered (MB)")
    return figure
