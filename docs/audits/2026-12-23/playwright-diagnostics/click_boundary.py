"""Audit only. Piggyback numeric click timing on the existing isolated scan."""

import json
import math
import time
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from playwright.sync_api import Locator

from testence.engine import outcome_snapshot
from testence.evidence import EvidenceWriter

TARGETS = {("banquets.ru.core-452", "s65"): 1, ("banquets.ru.core-464", "s79"): 2}

# In the isolated selector world. Times are observations, relative to the trusted
# click. No text, full DOM records, node identifiers or URLs leave the observer.
WATCH = """
    let pending, current, observer;
    function clear() {
        if (observer) observer.disconnect();
        pending = observer = undefined;
    }
    function clicked(event) {
        if (!event.isTrusted) return;
        clear();
        const button = event.target.closest?.('button');
        if (!button) return;
        const label = button.textContent.trim();
        const kind = label === 'Сохранить' ? 1 : label === 'Вернуть правило' ? 2 : 0;
        if (!kind) return;
        const start = performance.now();
        const state = () => !button.isConnected ? 1 :
            button.closest('dialog:not([open])') ? 2 :
            button.textContent.trim() !== label ? 3 : 0;
        const sample = {kind, change: null, reason: 0};
        const inspect = () => {
            const reason = state();
            if (reason && sample.change === null) {
                sample.change = performance.now() - start;
                sample.reason = reason;
                observer.disconnect();
            }
            return reason;
        };
        observer = new MutationObserver(inspect);
        observer.observe(document, {subtree:true, childList:true, characterData:true,
                                    attributes:true, attributeFilter:['open']});
        pending = () => {
            sample.state = inspect();
            sample.read = performance.now() - start;
            sample.same = null;
            return {sample, button};
        };
    }
    document.addEventListener('click', clicked, {capture:true, passive:true});
"""


def instrument():
    script = outcome_snapshot.SELECTOR
    for old, new in (
        ("let events, count, sample;", "let events, count, sample;" + WATCH),
        (
            'sample = root.createElement("input");',
            """
            sample = root.createElement("input");
            current = pending?.();
            clear();
            if (current) sample.value = JSON.stringify([current.sample, ""]);
            queueMicrotask(() => { current = undefined; });
        """,
        ),
        (
            "return [];",
            """if (current) {
                current.sample.same = root === current.button;
                sample.value = JSON.stringify([current.sample, sample.value]);
            }
            return [];""",
        ),
    ):
        assert old in script
        script = script.replace(old, new, 1)
    return script


def valid(row):
    assert set(row) == {"kind", "change", "reason", "state", "read", "same"}
    assert type(row["kind"]) is int and row["kind"] in (1, 2)
    assert row["same"] is None or type(row["same"]) is bool
    assert type(row["read"]) in (float, int) and math.isfinite(row["read"]) and row["read"] >= 0
    for key in ("reason", "state"):
        assert type(row[key]) is int and row[key] in range(4)
    if row["change"] is None:
        assert row["reason"] == row["state"] == 0
    else:
        assert type(row["change"]) in (int, float)
        assert row["reason"] and 0 <= row["change"] <= row["read"]


@contextmanager
def observe(folder, delay=False):
    original = Locator.input_value
    emit = EvidenceWriter.emit
    path = folder / "click-boundary.json"
    assert not path.exists()
    active = []
    rows = []

    def read(self, *args, **kwargs):
        selector = self._impl_obj._selector
        if not selector.startswith("testence_scan=sample >> internal:or="):
            return original(self, *args, **kwargs)
        if delay and active and active[-1]["key"] in TARGETS:
            # Inject transport latency only after the actual operation returns.
            time.sleep(0.18)
        value = original(self, *args, **kwargs)
        if not value.startswith("["):
            return value
        row, raw = json.loads(value)
        valid(row)
        assert type(raw) is str and bool(raw) == (row["same"] is not None)
        assert active and "row" not in active[-1]
        active[-1]["row"] = row
        return raw

    def send(self, kind, *args, **kwargs):
        event = emit(self, kind, *args, **kwargs)
        if kind == "step.start":
            assert len(active) == event.payload["depth"]
            active.append({"key": (event.payload.get("case_id"), event.payload.get("step"))})
        if kind == "step.end":
            frame = active.pop()
            assert len(active) == event.payload["depth"]
            assert frame["key"] == (event.payload.get("case_id"), event.payload.get("step"))
            if "row" in frame:
                rows.append([event.seq, frame["row"]])
        return event

    with (
        patch.object(outcome_snapshot, "SELECTOR", instrument()),
        patch.object(Locator, "input_value", read),
        patch.object(EvidenceWriter, "emit", send),
    ):
        try:
            yield
        finally:
            with path.open("x", encoding="utf-8") as file:
                json.dump(rows, file, allow_nan=False)
            assert not active


def install(session, folder, mode):
    assert __debug__ and mode in ("normal", "delay")
    stack = ExitStack()
    session.config.add_cleanup(stack.close)
    stack.enter_context(observe(folder, mode == "delay"))
