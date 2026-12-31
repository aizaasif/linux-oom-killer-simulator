"""Drives the real Streamlit app without a browser."""

import pytest
from streamlit.testing.v1 import AppTest

from .conftest import ROOT


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("OOM_SIM_DB", str(tmp_path / "ui.db"))
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception
    return at


def metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


def messages(at):
    return " ".join(e.value for kind in ("success", "info", "warning", "error")
                    for e in getattr(at, kind))


def click(at, key):
    at.button(key=key).click().run()
    assert not at.exception, at.exception
    return at


def test_load_sample_and_overview(app):
    click(app, "load_sample")
    assert metric(app, "Used RAM") == "3750 MB"
    assert metric(app, "Available RAM") == "346 MB"


def test_create_process_triggers_oom(app):
    click(app, "load_sample")
    app.text_input(key="new_name").input("game")
    app.number_input(key="new_memory").set_value(700)
    next(b for b in app.button if b.label == "Create process").click().run()
    assert not app.exception
    assert "Started game" in messages(app)
    assert metric(app, "Used RAM") == "3650 MB"    # video-encoder was killed


def test_empty_name_shows_error(app):
    next(b for b in app.button if b.label == "Create process").click().run()
    assert "name cannot be empty" in messages(app)


def test_grow_trigger_protect_and_stop(app):
    click(app, "load_sample")
    app.number_input(key="grow_mb").set_value(100)
    click(app, "grow")
    assert metric(app, "Used RAM") == "3850 MB"
    click(app, "trigger")
    assert "OOM event" in messages(app)
    click(app, "toggle")
    assert "removed from systemd" in messages(app)   # first process is systemd
    click(app, "stop")
    assert "systemd stopped" in messages(app)


def test_comparison_and_history(app):
    click(app, "load_sample")
    click(app, "compare")
    table = next(d.value for d in app.dataframe if "First victim" in d.value.columns)
    assert list(table["Recovered (MB)"]) == [1200, 200, 800]
    click(app, "trigger")
    assert any("Event ID" in d.value.columns for d in app.dataframe)
    app.checkbox(key="confirm_clear").check().run()
    click(app, "clear_history")
    assert "No OOM events recorded yet" in messages(app)


def test_ram_below_usage_is_refused_and_reset(app):
    click(app, "load_sample")
    app.number_input(key="total_ram").set_value(100)
    click(app, "apply_ram")
    assert "Total RAM cannot be 100" in messages(app)
    click(app, "reset")
    assert metric(app, "Used RAM") == "0 MB"
