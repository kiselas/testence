"""Fixture appended to the temporary local order project."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.environ["LAB59_TOOLS"])
from renderer import Trace  # noqa: E402


class ActionTrace(Trace):
    def collect(self, data):
        super().collect(data)
        for e in data["value"]:
            # Trace.collect already kept complete events of at least five milliseconds.
            if e["ph"] == "X" and e.get("dur", 0) >= 5000:
                continue
            if e.get("name") in (
                "RequestAnimationFrame",
                "FireAnimationFrame",
                "CancelAnimationFrame",
            ):
                self.events.append(
                    (e["pid"], e["tid"], e["ts"] / 1000, e.get("dur", 0) / 1000, -1, e["name"])
                )


@pytest.fixture
def renderer_trace(ex, request):
    if os.environ["LAB59_MODE"] == "control":
        yield
        return
    worker = os.environ["PYTEST_XDIST_WORKER"]
    number = request.node.callspec.params["number"]
    trace = ActionTrace()
    trace.begin(ex.engine.native_page())
    try:
        yield
    finally:
        trace.flush(ex.engine, Path(f"{worker}-{number}.spans.json"))
