"""Isolated Playwright 1.62 experiment. Never enable this in the shipped engine."""

from __future__ import annotations

import hashlib
import json
import linecache
import math
import statistics
import sys
import threading
import time
import traceback
from contextlib import contextmanager, nullcontext
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from types import FrameType
from unittest.mock import patch

from playwright._impl import _connection, _sync_base
from playwright.sync_api import Error, _generated
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target, outcome_snapshot, playwright_cdp, playwright_wait

PIN = {
    _sync_base: "f9924a820f7e74ddd71514598142363f3484c364178935eefbe80f9db8998997",
    _connection: "1e323ddddbc6fe2c5739760059b6cd5d7cc7b1456547ec8ce44023e4774a9d6e",
}
BUTTON = Target("role", "button", name="Add")
TOTAL = Target("css", "#total")
PAGE = """<button>Add</button><output id="total">0</output>
<script>
let trusted = 0, untrusted = 0;
document.querySelector('button').onclick = event => {
    if (event.isTrusted) trusted++; else untrusted++;
    document.querySelector('#total').textContent = String(trusted);
};
</script>"""


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_binding():
    if (
        sys.version_info[:2] != (3, 13)
        or sys.implementation.name != "cpython"
        or version("playwright") != "1.62.0"
    ):
        raise RuntimeError("Requires CPython 3.13 and Playwright Python 1.62.0")
    if getattr(_sync_base, "traceback", None) is not traceback or any(
        digest(m.__file__) != pin for m, pin in PIN.items()
    ):
        raise RuntimeError("Unaudited or already instrumented Playwright binding")


class Locations:
    """Only coordinates survive the call. No live frames, globals or locals."""

    __slots__ = ("rows",)

    def __init__(self, rows):
        self.rows = rows

    def format(self):
        for name in {name for name, _, _ in self.rows}:
            linecache.checkcache(name)
        summary = traceback.StackSummary.from_list(
            [
                traceback.FrameSummary(name, line, method)
                for name, line, method in reversed(self.rows)
            ]
        )
        return summary.format()


def capture(frames, allowed):
    rows = []
    for frame, number in frames:
        code = frame.f_code
        if code.co_filename not in allowed:
            return None
        rows.append((code.co_filename, number, code.co_name))
    return Locations(rows)


class TraceSource:
    """Narrow replacement for the single extract_stack reference inside SyncBase._sync."""

    def __init__(self, allowed, verify):
        self.thread = threading.get_ident()
        self.allowed = allowed
        self.verify = verify
        self.captures = 0
        self.fallbacks = 0
        self.mismatches = 0

    def extract_stack(self, f: FrameType | None = None, limit: int | None = None):
        caller = sys._getframe(1) if f is None else f
        if self.thread != threading.get_ident() or f is not None or limit != 10:
            return traceback.extract_stack(caller, limit=limit)
        sample = capture(islice(traceback.walk_stack(caller), 10), self.allowed)
        if sample is None:
            self.fallbacks += 1
            return traceback.extract_stack(caller, limit=limit)
        self.captures += 1
        if self.verify:
            # Playwright has already scheduled the coroutine. Finish the operation
            # with the native stack before reporting a difference at scope exit.
            native = traceback.extract_stack(caller, limit=limit)
            try:
                self.mismatches += int(sample.format() != native.format())
            except Exception:
                self.mismatches += 1
            return native
        return sample


@contextmanager
def isolated(*, verify=False, native=False):
    check_binding()
    files = {str(Path(__file__).resolve())}
    for module in (_sync_base, _generated, playwright_cdp, playwright_wait, outcome_snapshot):
        if not module.__file__:
            raise RuntimeError("Experiment requires fixed source files")
        files.add(str(Path(module.__file__).resolve()))
    before = {name: digest(name) for name in files}
    proxy = TraceSource(files, verify)
    try:
        # Restrict the replacement to the binding's module variable in this
        # dedicated bench process. Do not patch Python traceback or the API stack.
        with nullcontext() if native else patch.object(_sync_base, "traceback", proxy):
            yield None if native else proxy
        if proxy.mismatches:
            raise AssertionError("error stack changed")
    finally:
        if getattr(_sync_base, "traceback", None) is not traceback or any(
            digest(name) != h for name, h in before.items()
        ):
            raise RuntimeError("Changed source or telemetry hook")


def errors(engine):
    page = engine.native_page()
    outcomes = []
    for markup in (
        "<button>Add</button>" * 2,
        "<button disabled>Add</button>",
        "<button hidden>Add</button>",
        "<button>Add</button><div style='position:fixed;inset:0;background:white'></div>",
        "",
    ):
        page.set_content(
            markup + "<script>window.presses=0;document.onclick=()=>window.presses++</script>"
        )
        try:
            engine.click(BUTTON)
        except Error as exc:
            if "disabled" in markup or "hidden" in markup or "fixed" in markup or not markup:
                if not isinstance(exc, PlaywrightTimeout):
                    raise AssertionError("wrong timeout type") from exc
            elif "strict mode violation" not in str(exc):
                raise AssertionError("missing ambiguity") from exc
            if not exc.stack or "engine.click(BUTTON)" not in exc.stack:
                raise AssertionError("missing click stack") from exc
            outcomes.append((type(exc), exc.stack))
        else:
            raise AssertionError("invalid click succeeded")
        if page.evaluate("window.presses") != 0:
            raise AssertionError("unexpected input")
    return outcomes


def exercise(engine, start):
    engine.click(BUTTON)
    engine.expect_text(TOTAL, str(start + 1))
    sample = engine.element_fingerprint(BUTTON)
    if sample.get("tag") != "button" or sample.get("text") != "Add":
        raise AssertionError("missing post-click diagnostic")


def main():
    check_binding()
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=450)
    try:
        engine.start()
        page = engine.native_page()
        # The same source line in each arm is significant for exact error parity.
        failures = []
        for mode in ("native", "audit", "deferred"):
            with isolated(native=mode == "native", verify=mode == "audit") as probe:
                failures.append(errors(engine))
                if probe and (probe.fallbacks or not probe.captures):
                    raise AssertionError("unmeasured failure path")
        if failures[0] != failures[1] or failures[0] != failures[2]:
            raise AssertionError("error type or source changed")
        page.set_content(PAGE)
        with isolated(verify=True) as probe:
            exercise(engine, 0)
            if probe.fallbacks or probe.captures < 3:
                raise AssertionError("unmeasured click path")
        engine.reset_taps()
        total = 1
        samples: dict[str, list[float]] = {"native": [], "deferred": []}
        cpu: dict[str, list[float]] = {arm: [] for arm in samples}
        deltas = []
        for i in range(12):
            order = list(samples)[:: 1 if i % 2 == 0 else -1]
            difference = 0.0
            for arm in (*order, *reversed(order)):
                with isolated(native=arm == "native") as probe:
                    t = time.perf_counter_ns()
                    c = time.process_time_ns()
                    for _ in range(6):
                        exercise(engine, total)
                        total += 1
                    cpu[arm].append((time.process_time_ns() - c) / 1e6)
                    elapsed = (time.perf_counter_ns() - t) / 1e6
                    if probe and (probe.fallbacks or probe.captures < 18):
                        raise AssertionError("unexpected fallback")
                if page.evaluate("[trusted,untrusted]") != [total, 0]:
                    raise AssertionError("wrong event count")
                waits = engine.wait_ledger()
                if [w["op"] for w in waits] != ["click", "expect_text"] * 6 or not all(
                    w["ok"] for w in waits
                ):
                    raise AssertionError("incomplete engine ledger")
                engine.reset_taps()
                samples[arm].append(elapsed)
                difference += elapsed if arm == "native" else -elapsed
            deltas.append(difference / 12)
        print(
            json.dumps(
                {
                    "trusted": total,
                    "negative_cases_per_arm": len(failures[0]),
                    "block_ms": samples,
                    "host_cpu_ms": cpu,
                    "p95_block_ms": {
                        k: sorted(v)[math.ceil(0.95 * len(v)) - 1] for k, v in samples.items()
                    },
                    "median_paired_ms_saved_per_click_and_check": statistics.median(deltas),
                    "faster_blocks": sum(d > 0 for d in deltas),
                },
                allow_nan=False,
            )
        )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
