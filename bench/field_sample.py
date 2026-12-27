"""Paired cost of the same visible field check with a fresh private fingerprint."""

from __future__ import annotations

import json
import math
import statistics
import time
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

from playwright._impl._connection import Channel

from testence.assurance import ui_steps
from testence.dsl import Actions
from testence.engine import Target, playwright_cdp, playwright_wait
from testence.evidence import EvidenceWriter
from testence.timing_fingerprints import FingerprintReads

PRIVATE = "synthetic-private-choice"
ARMS = ("separate", "combined")
HTML = """
<input aria-label="Days" id="days" value="synthetic-private-choice">
<textarea aria-label="Note" id="note">synthetic-private-choice</textarea>
<select aria-label="Slot" id="slot"><option value="synthetic-private-choice">first</option></select>
"""


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def measure(engine, target, arm, *, probes=None):
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append({"kind": kind, **data}))
    # No store in either arm. "once" therefore performs a fresh separate
    # diagnostic on every call with the original Playwright locator.
    ex = Actions(
        engine,
        cast(EvidenceWriter, writer),
        "case",
        fingerprints="once" if arm == "separate" else "every-green",
    )
    t = time.perf_counter_ns()
    ex.expect_value(target, PRIVATE, claim_id="field", assertion_id="a.field")
    elapsed = (time.perf_counter_ns() - t) / 1e6
    start, check, end = events
    require(ui_steps(events).get("a.field") is start, "unbound field check")
    require(check["outcome"] == "passed" and end["status"] == "ok", "missing positive result")
    require(
        check["actual"] == {"target": target.describe(), "matched": True, "visible": True},
        "result changed",
    )
    require(("fingerprint_read_us" in end) == (arm == "separate"), "unexpected separate read")
    require(end["fingerprint"] and end["fingerprint"]["text"] == "", "missing private fingerprint")
    reads = FingerprintReads()
    reads.add(start, end, end["duration_ms"], 0)
    summary = reads.result(complete=True)
    require(summary and summary["complete"], "incomplete fingerprint timing")
    require(summary and summary["n"] == int(arm == "separate"), "wrong measured read count")
    require(summary and summary["inline"] == int(arm == "combined"), "wrong inline count")
    require(PRIVATE not in json.dumps(events), "value escaped")
    (wait,) = engine.wait_ledger()
    require(wait["op"] == "expect_value" and wait["ok"], "missing wait")
    if probes is not None:
        probes.append(wait["field_probes"])
    engine.reset_taps()
    return elapsed, end["fingerprint"]


def commands(engine, target, arm):
    original = Channel.send
    calls = []

    async def audit(self, method, timeout_calculator, params=None, *args, **kwargs):
        calls.append(method)
        return await original(self, method, timeout_calculator, params, *args, **kwargs)

    with patch.object(Channel, "send", audit):
        _, snapshot = measure(engine, target, arm)
    require(calls[0] == "evalOnSelectorAll", "wrong check")
    require(len(calls) == (2 if arm == "separate" else 1), "unexpected command count")
    return calls, snapshot


def study(engine, target):
    engine.reset_taps()
    calls, expected = commands(engine, target, "separate")
    single, actual = commands(engine, target, "combined")
    require(actual == expected, "diagnostics disagree")
    elapsed: dict[str, list[float]] = {arm: [] for arm in ARMS}
    savings = []
    for i in range(16):
        order = ARMS if i % 2 == 0 else ARMS[::-1]
        delta = 0.0
        for arm in (*order, *reversed(order)):
            ms, snapshot = measure(engine, target, arm)
            require(expected == snapshot, "changed fingerprint")
            elapsed[arm].append(ms)
            delta += ms if arm == "separate" else -ms
        savings.append(delta / 2)
    return {
        "commands": {"separate": calls, "combined": single},
        "median_ms": {k: statistics.median(v) for k, v in elapsed.items()},
        "p95_ms": {k: sorted(v)[math.ceil(len(v) * 0.95) - 1] for k, v in elapsed.items()},
        "paired_ms_saved_per_check": statistics.median(savings),
        "faster_blocks": sum(delta > 0 for delta in savings),
        "samples_ms": elapsed,
    }


def main():
    require(playwright_wait._driver_version == "1.62.0", "use Playwright Python 1.62.0")
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        page.set_content(HTML)
        cases = {
            "css": Target("css", "#days"),
            "role": Target("role", "textbox", name="Days"),
            "textarea": Target("label", "Note"),
            "select": Target("label", "Slot"),
        }
        report = {name: study(engine, target) for name, target in cases.items()}
        page.set_content("<iframe></iframe>")
        page.frames[1].set_content(HTML)
        with engine.frame(Target("css", "iframe")):
            report["frame"] = study(engine, cases["role"])
        print(json.dumps(report, allow_nan=False))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
