"""Alternate ungrouped UI checks and compare operation dictionaries at db31838."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from timeit import Timer

from measure import HTML, bind, contract, stats, trial, verify

from testence.dsl.steps import _EngineOperation
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

PAIRS = 120
WARM_UP = 10
CALLS = 100_000


def previous(op):
    return {
        "producer": op.producer,
        "engine_type": op.engine_type,
        "method": op.method,
        "dispatch": op.dispatch,
        **({"together": op.together} if op.together else {}),
        **({"browser_context": op.browser_context} if op.browser_context else {}),
        **({"ticks": op.ticks} if op.ticks is not None else {}),
        **({"preset": op.preset} if op.preset is not None else {}),
    }


def fields():
    results = {}
    for case, kwargs in (
        ("plain", {}),
        ("context", {"browser_context": "a" * 32}),
        ("group", {"browser_context": "a" * 32, "together": "row"}),
        ("clock", {"browser_context": "a" * 32, "ticks": 0}),
        ("preset", {"browser_context": "a" * 32, "preset": False}),
    ):
        op = _EngineOperation("dsl", "engine", "action", **kwargs)
        if list(previous(op).items()) != list(op.to_json().items()):
            raise RuntimeError("changed operation shape")
        timers = [
            Timer(lambda f=f, value=op: f(value)) for f in (previous, _EngineOperation.to_json)
        ]
        samples = [[], []]
        for i in range(12):
            for j in (i % 2, 1 - i % 2):
                elapsed = timers[j].timeit(CALLS) * 1e9 / CALLS
                if i >= 2:
                    samples[j].append(elapsed)
        results[case] = [median(sample) for sample in samples]
    return results


def check(path, enabled):
    total = verify(path)
    if total != PAIRS + WARM_UP:
        raise RuntimeError("incomplete trial")
    count = 0
    contexts = set()
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            event = json.loads(line)
            if event["kind"] == "test.start":
                context = None
            if event["kind"] not in {"step.start", "step.end"}:
                continue
            count += 1
            op = event["operation"]
            if enabled:
                value = op["browser_context"]
                if not value or (context is not None and value != context):
                    raise RuntimeError("context mismatch")
                context = value
                contexts.add(value)
            elif "browser_context" in op:
                raise RuntimeError("unexpected context")
    if count != total * 6 or len(contexts) != total * int(enabled):
        raise RuntimeError("incomplete operation metadata")
    return {"cases": total, "edges": count, "bytes_per_case": path.stat().st_size / total}


def measure(engine, root):
    engine.native_page().set_content(HTML)
    ctx = contract(False)
    meta = ctx.ledger_context()
    samples = [[], []]
    with (
        EvidenceWriter(root / "plain", project_id="audit") as plain,
        EvidenceWriter(root / "enabled", project_id="audit") as enabled,
    ):
        for i in range(PAIRS + WARM_UP):
            for j in (i % 2, 1 - i % 2):
                writer = (plain, enabled)[j]
                case = f"reward-{i}-{j}"
                ex = bind(writer, case, engine, ctx, meta)
                start = perf_counter_ns()
                if j:
                    ex.record_browser_context()
                trial(ex, False)
                elapsed = (perf_counter_ns() - start) / 1e6
                writer.emit("test.end", test=case, status="passed")
                writer.unbind_test(case)
                if i >= WARM_UP:
                    samples[j].append(elapsed)
    return {
        "pairs": PAIRS,
        "plain": stats(samples[0]) | check(plain.path, False),
        "enabled": stats(samples[1]) | check(enabled.path, True),
    }


if __name__ == "__main__":
    print(json.dumps({"ns_per_operation": fields()}))
    browser = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium", trace="on"
    )
    try:
        browser.start()
        with tempfile.TemporaryDirectory() as tmp:
            print(json.dumps(measure(browser, Path(tmp))))
    finally:
        browser.stop()
