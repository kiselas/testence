"""Paired Playwright experiment for the state, final visibility and diagnostic of a button."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from unittest.mock import patch
from uuid import uuid4

from playwright._impl._connection import Channel
from playwright.sync_api import Error

from testence.engine import Target, playwright_wait
from testence.engine._fingerprint import valid_fingerprint
from testence.engine.playwright_cdp import PlaywrightCdpEngine

ROLE = Target("role", "button", name="Save")
CSS = Target("css", "#save")
BUTTON = '<button id="save">Save</button>'
ARMS = ("separate", "combined")

# Leave the strict state query's result intact. A new document has a new
# selector instance and a clone cannot inherit a WeakMap entry. Keep no
# live reference to the node after the synchronous confirmation query.
SELECTOR = """(() => {
    const seen = new WeakMap();
    let sample;
    let remaining;
    function queryAll(root, token) {
        if (token === "entry") {
            remaining = 1;
            return [];
        }
        if (token === "unique") {
            // Count the original matches before Playwright filters visibility.
            if (remaining !== 1) throw new Error("strict mode violation: ambiguous button entry");
            remaining = 0;
            return [root];
        }
        if (token.startsWith("remember-")) {
            seen.set(root, token.slice(9));
            return [root];
        }
        if (token.startsWith("begin-")) {
            sample = {key: token.slice(6)};
            queueMicrotask(() => { sample = undefined; });
            return [];
        }
        if (!sample) throw new Error("missing button scan");
        if (token === "duplicate") sample.duplicate = true;
        else if (token === "visible") sample.node = root;
        else if (token === "state") sample.state = root;
        else if (token === "end") {
            const {key, node, state, duplicate} = sample;
            sample = undefined;
            let status, fp = null;
            if (duplicate) status = "duplicate";
            else if (!node || !node.isConnected || node.ownerDocument !== document)
                status = "absent";
            else if (seen.get(node) !== key) status = "replacement";
            else if (!(node instanceof HTMLButtonElement)) status = "unsupported";
            else if (node !== state) status = "changed";
            else {
                status = "matched";
                fp = (__FINGERPRINT__)(node);
            }
            if (node) seen.delete(node);
            const result = root.createElement("input");
            result.value = JSON.stringify([status, fp]);
            return [result];
        } else throw new Error("unknown button marker");
        return [];
    }
    return {queryAll, query(root, token) {return queryAll(root, token)[0] || null;}};
})()""".replace("__FINGERPRINT__", PlaywrightCdpEngine._CURRENT_FINGERPRINT)


def decode(raw):
    pair = json.loads(raw)
    if isinstance(pair, list) and len(pair) == 2:
        status, fp = pair
        if status == "matched" and valid_fingerprint(fp) and fp["tag"] == "button":
            return fp
        if fp is None:
            if status == "duplicate":
                raise Error("strict mode violation in button sample")
            if status in ("absent", "replacement", "unsupported", "changed"):
                raise AssertionError(status)
    raise ValueError("invalid button sample")


def register(engine):
    if playwright_wait._driver_version != "1.62.0":
        raise RuntimeError("requires Playwright 1.62.0")
    engine._pw.selectors.register("lab_button", SELECTOR, content_script=True)
    # Create a new document after registration, even on an already-used page.
    engine.native_page().goto("data:text/html,<title>button</title>")


def observe(engine, target, enabled, arm, *, after_state=None, full=False):
    if target not in (ROLE, CSS) or arm not in ARMS or type(enabled) is not bool:
        raise ValueError("unknown fixture")
    deadline = time.monotonic() + 1
    page = engine.native_page()
    locator = engine._locate(target)
    if (
        engine._scope is not page
        or engine._tracing
        or not playwright_wait.page_selector(page, locator)
    ):
        raise ValueError("outside button lab")
    key = uuid4().hex if arm == "combined" else None
    state = locator
    if full:
        if key:
            # Reset on every native poll, including the native expectation tail.
            # Only a single visible node can reach the native state predicate.
            unique = locator.locator("lab_button=unique")
            state = page.locator("lab_button=entry").or_(playwright_wait.visible_only(unique))
        else:
            engine.expect_visible(
                target, timeout_ms=engine._remaining_state_budget(deadline, 1000, "entry")
            )
    if key:
        state = state.locator(f"lab_button=remember-{key}")
    engine._wait_for_enabled(state, enabled, 1000, deadline if full else time.monotonic() + 1)
    if after_state is not None:
        after_state()
    if full and time.monotonic() > deadline:
        raise AssertionError("late button state")
    if not key:
        if not engine.is_visible(target):
            raise AssertionError("absent")
        fp = engine.element_fingerprint(target)
        if not valid_fingerprint(fp):
            raise ValueError("missing separate fingerprint")
        if full and time.monotonic() > deadline:
            raise AssertionError("late button sample")
        return fp
    # Test multiplicity BEFORE either filter. Only the native role engine
    # decides disabled (including inheritance and fieldset exceptions).
    wanted = page.get_by_role("button", disabled=not enabled, include_hidden=True)
    scan = (
        page.locator(f"lab_button=begin-{key}")
        .or_(locator.nth(1).locator("lab_button=duplicate"))
        .or_(playwright_wait.visible_only(locator).first.locator("lab_button=visible"))
        .or_(locator.and_(wanted).first.locator("lab_button=state"))
        .or_(page.locator("lab_button=end"))
    )
    timeout = engine._remaining_state_budget(deadline, 500, "button sample") if full else 500
    fp = decode(scan.input_value(timeout=timeout))
    if full and time.monotonic() > deadline:
        raise AssertionError("late button sample")
    return fp


def audit(engine, target, enabled, arm, *, full=False):
    methods = []
    original = Channel.send

    async def record(self, method, *args, **kwargs):
        methods.append(method)
        return await original(self, method, *args, **kwargs)

    with patch.object(Channel, "send", record):
        fp = observe(engine, target, enabled, arm, full=full)
    expected = ["isEnabled" if enabled else "isDisabled"]
    if arm == "separate":
        if full:
            expected.insert(0, "waitForSelector")
        expected.extend(["isVisible", "inputValue" if target == ROLE else "evaluateExpression"])
    else:
        expected.append("inputValue")
    if methods != expected:
        raise AssertionError(methods)
    return methods, fp


def study(engine, target, enabled, *, full=False):
    calls, expected = audit(engine, target, enabled, "separate", full=full)
    single, actual = audit(engine, target, enabled, "combined", full=full)
    if expected != actual:
        raise AssertionError("inconsistent diagnostics")
    samples: dict[str, list[float]] = {arm: [] for arm in ARMS}
    savings = []
    for i in range(16):
        order = ARMS if i % 2 == 0 else ARMS[::-1]
        delta = 0.0
        for arm in (*order, *reversed(order)):
            start = time.perf_counter_ns()
            fp = observe(engine, target, enabled, arm, full=full)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if fp != expected:
                raise AssertionError("changed fingerprint")
            samples[arm].append(elapsed)
            delta += elapsed if arm == "separate" else -elapsed
        savings.append(delta / 2)
    return {
        "commands": {"separate": calls, "combined": single},
        "median_ms": {k: statistics.median(v) for k, v in samples.items()},
        "p95_ms": {k: sorted(v)[math.ceil(len(v) * 0.95) - 1] for k, v in samples.items()},
        "paired_ms_saved_per_check": statistics.median(savings),
        "faster_blocks": sum(delta > 0 for delta in savings),
        "samples_ms": samples,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--full", action="store_true", help="Include initial visibility in both arms"
    )
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        register(engine)
        report = {}
        for peers in (0, 250):
            for enabled in (True, False):
                html = BUTTON if enabled else f"<fieldset disabled>{BUTTON}</fieldset>"
                engine.native_page().set_content("<button>Other</button>" * peers + html)
                for target in (ROLE, CSS):
                    report[f"{target.kind}-{peers}-{enabled}"] = study(
                        engine, target, enabled, full=args.full
                    )
                    engine.reset_taps()
        print(json.dumps(report, allow_nan=False))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
