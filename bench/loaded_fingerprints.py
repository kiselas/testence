"""Profile fresh diagnostic reads on a populated page, retaining strict UI checks."""

from __future__ import annotations

import json
import math
import statistics
import sys
import tempfile
from collections import Counter
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from testence.dsl import Actions  # noqa: E402
from testence.engine import Target, playwright_cdp  # noqa: E402
from testence.evidence import EvidenceWriter  # noqa: E402
from testence.fingerprints import FingerprintStore  # noqa: E402

HEADING = Target("role", "heading", name="Analytics", exact=True)
SAVE = Target("css", '.panel button.action[data-slot="save"]')
ROWS = 16
HTML = (
    '<!doctype html><main><h1 id="dashboard">Analytics</h1>'
    + "".join(
        f"<section><h2>Offer {i}</h2><p>Details</p><button>Open</button></section>"
        for i in range(250)
    )
    + '<section class="panel"><button class="action" data-slot="save" id="original">Save</button>'
    + "".join(
        f'<span aria-label="row-{i}" class="row" id="row-{i}">{i}</span>' for i in range(ROWS)
    )
    + "</section></main>"
)


def handles(page):
    return Counter(
        obj._type
        for obj in page._impl_obj._connection._objects.values()
        if obj._type in {"ElementHandle", "JSHandle"}
    )


def metrics(values):
    return {
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 3),
    }


def snapshot_cost(engine, page, target, expected_id):
    values = []
    before = handles(page)
    for i in range(33):
        start = perf_counter()
        actual = engine.element_fingerprint(target)
        elapsed = (perf_counter() - start) * 1000
        if expected_id is None:
            assert actual == {}
        else:
            assert actual["id"] == expected_id
        if i:
            values.append(elapsed)
    after = handles(page)
    assert not (after - before)
    return {**metrics(values), "retained": dict(after - before)}


def snapshot_matrix(engine, page):
    results = {}
    controls = {}
    for mode in ("locator", "direct"):
        page.set_content(HTML)
        override = (
            patch.object(playwright_cdp, "is_simple_css", lambda *_: False)
            if mode == "locator"
            else nullcontext()
        )
        with override:
            observations = []
            rows = {}
            for state, expected in (
                ("stable", "original"),
                ("replaced", "new"),
                ("duplicate", "new"),
                ("removed", None),
            ):
                if state == "replaced":
                    page.eval_on_selector(
                        "#original",
                        "el=>el.replaceWith(Object.assign(el.cloneNode(true),{id:'new'}))",
                    )
                elif state == "duplicate":
                    page.eval_on_selector(
                        "#new", "el=>el.after(Object.assign(el.cloneNode(true),{id:'other'}))"
                    )
                elif state == "removed":
                    page.evaluate(
                        "document.querySelectorAll('.panel button').forEach(el=>el.remove())"
                    )
                # A diagnostic describes the first match. Only a strict UI assertion proves uniqueness.
                try:
                    engine.expect_visible(SAVE, timeout_ms=200)
                except (PlaywrightError, AssertionError) as exc:
                    if state == "duplicate":
                        assert isinstance(exc, PlaywrightError) and "strict mode violation" in str(
                            exc
                        )
                    else:
                        assert state == "removed" and isinstance(exc, AssertionError)
                    outcome = type(exc).__name__
                else:
                    assert state in ("stable", "replaced")
                    outcome = "passed"
                rows[state] = snapshot_cost(engine, page, SAVE, expected)
                observations.append((state, outcome, engine.element_fingerprint(SAVE)))
            controls[mode] = observations
            results[mode] = rows
    assert controls["locator"] == controls["direct"]
    return results, controls["direct"]


def replay(engine, directory):
    started = perf_counter()
    store = FingerprintStore(directory / "fp.json", worker="")
    with EvidenceWriter(directory, worker="") as writer:
        ex = Actions(engine, writer, "loaded.py::rows", store=store)
        for i in range(ROWS):
            selector = (".panel span.row" if i % 2 else "") + f'[aria-label="row-{i}"]'
            ex.expect_text(
                Target("css", selector), str(i), claim_id="rows", assertion_id=f"rows.item-{i}"
            )
        path = writer.path
    store.flush()
    ms = (perf_counter() - started) * 1000
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    steps = [e for e in events if e["kind"] == "step.end"]
    assert [s["status"] for s in steps] == ["ok"] * ROWS
    fps = [s["fingerprint"] for s in steps]
    assert [(fp["id"], fp["text"]) for fp in fps] == [(f"row-{i}", str(i)) for i in range(ROWS)]
    assert [(e["assertion_id"], e["outcome"]) for e in events if e["kind"] == "assertion"] == [
        (f"rows.item-{i}", "passed") for i in range(ROWS)
    ]
    return round(ms, 3), fps


def run(engine, directory):
    page = engine.native_page()
    page.set_content(HTML)
    if not playwright_cdp.is_simple_css(page.locator(SAVE.value), SAVE.value):
        raise RuntimeError("The direct attribute diagnostic is unavailable")
    engine.expect_visible(HEADING)
    heading = snapshot_cost(engine, page, HEADING, "dashboard")
    matrix, controls = snapshot_matrix(engine, page)
    page.set_content(HTML)
    timings = {"locator": [], "direct": []}
    reference = None
    for block in range(7):
        for slot, mode in enumerate(("locator", "direct", "direct", "locator")):
            override = (
                patch.object(playwright_cdp, "is_simple_css", lambda *_: False)
                if mode == "locator"
                else nullcontext()
            )
            with override:
                ms, observed = replay(engine, directory / f"{block}-{slot}")
            if reference is None:
                reference = observed
            assert observed == reference
            if block:
                timings[mode].append(ms)
    return {
        "playwright": version("playwright"),
        "heading": heading,
        "snapshots": matrix,
        "controls": controls,
        "replay": {name: metrics(values) for name, values in timings.items()},
        "paired_ms": timings,
    }


if __name__ == "__main__":
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        with tempfile.TemporaryDirectory() as root:
            print(json.dumps(run(engine, Path(root))))
    finally:
        engine.stop()
