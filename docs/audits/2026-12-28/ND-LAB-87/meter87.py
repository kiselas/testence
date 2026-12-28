"""Separate Chromium task time probe. Measure around the visibility check only."""

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def activity(ex, variant, monkeypatch):
    page = ex.engine._require_page()
    session = page.context.new_cdp_session(page)
    session.send("Performance.enable")
    original_wait = ex.engine.expect_visible
    activity = []

    def counters():
        metrics = session.send("Performance.getMetrics")["metrics"]
        return {entry["name"]: entry["value"] for entry in metrics}

    def measured(*args, **kwargs):
        start = counters()
        original_wait(*args, **kwargs)
        stop = counters()
        activity.append(
            {
                key: (stop[key] - start[key]) * 1000
                for key in (
                    "TaskDuration",
                    "ScriptDuration",
                    "LayoutDuration",
                    "RecalcStyleDuration",
                )
            }
        )

    monkeypatch.setattr(ex.engine, "expect_visible", measured)
    yield
    session.detach()
    assert len(activity) == 2
    with Path(__file__).with_name(f"metrics-{variant}.json").open("x") as handle:
        json.dump(activity, handle)
