"""Bound replay cost with fresh and stored diagnostic element descriptions."""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from testence.dsl import Actions, StepFailed  # noqa: E402
from testence.engine import Target, playwright_cdp  # noqa: E402
from testence.evidence import EvidenceWriter  # noqa: E402
from testence.fingerprints import FingerprintStore  # noqa: E402

ROWS = 16
HTML = "<!doctype html>" + "".join(
    f'<button id="b{i}" class="cta slot-{i}">{i}</button>' for i in range(ROWS)
)
TEST = "bench.py::test_rows"


def check(actions, i, selector):
    actions.expect_text(
        Target("css", selector),
        str(i),
        intent=f"check row {i}",
        claim_id="rows",
        assertion_id=f"rows.item-{i}",
    )


def replay(engine, root, policy, *, changed=False):
    started = time.perf_counter()
    store = FingerprintStore(root / "fp.json", worker="")
    with EvidenceWriter(root, worker="") as writer:
        actions = Actions(engine, writer, TEST, store=store, fingerprints=policy)
        for i in range(ROWS):
            selector = f"#b{i}" if i % 2 else f"button.cta.slot-{i}"
            if i == 0 and changed:
                selector = "#replacement"
            check(actions, i, selector)
        path = writer.path
    store.flush()
    ms = (time.perf_counter() - started) * 1000
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    steps = [e for e in events if e["kind"] == "step.end"]
    assert len(steps) == ROWS and all(e["status"] == "ok" for e in steps)
    assert [(e["assertion_id"], e["outcome"]) for e in events if e["kind"] == "assertion"] == [
        (f"rows.item-{i}", "passed") for i in range(ROWS)
    ]
    snapshots = [s.get("fingerprint") for s in steps]
    assert all(
        bool(fp) != (s.get("fingerprint_kept") == "stored")
        for fp, s in zip(snapshots, steps, strict=True)
    )
    return ms, snapshots


def negative_controls(engine, root):
    page = engine._require_page()
    page.set_content(HTML + '<button id="replacement">0</button>')
    _, snapshots = replay(engine, root, "once", changed=True)
    assert snapshots[0]["id"] == "replacement" and not any(snapshots[1:])
    for content, expected, message in [
        ('<button id="replacement">0</button>' * 2, PlaywrightError, "strict mode violation"),
        ('<button id="replacement">01</button>', AssertionError, "expected text '0' exactly"),
    ]:
        page.set_content(content)
        store = FingerprintStore(root / "fp.json", worker="")
        assert store.holds(TEST, "check row 0", Target("css", "#replacement").describe())
        with EvidenceWriter(root, worker="") as writer:
            actions = Actions(engine, writer, TEST, store=store, fingerprints="once")
            try:
                check(actions, 0, "#replacement")
            except StepFailed as exc:
                if not isinstance(exc.__cause__, expected) or message not in str(exc.__cause__):
                    raise
            else:
                raise AssertionError("stored baseline masked a broken check")


def run(engine, root):
    page = engine._require_page()
    page.set_content(HTML)
    for selector in ("#b1", "button.cta.slot-0"):
        if not playwright_cdp.is_simple_css(page.locator(selector), selector):
            raise RuntimeError("The direct CSS path is unavailable on this driver")
    _, reference = replay(engine, root / "reference", "once")
    assert [fp["id"] for fp in reference] == [f"b{i}" for i in range(ROWS)]
    modes = ("locator", "direct", "cold", "warm")
    values = {mode: [] for mode in modes}
    for block in range(7):
        for slot, mode in enumerate((*modes, *reversed(modes))):
            folder = root / "reference" if mode == "warm" else root / f"{block}-{slot}"
            policy = "once" if mode in ("cold", "warm") else "every-green"
            override = (
                patch.object(playwright_cdp, "is_simple_css", lambda *_: False)
                if mode == "locator"
                else nullcontext()
            )
            with override:
                elapsed, snapshots = replay(engine, folder, policy)
            assert snapshots == ([None] * ROWS if mode == "warm" else reference)
            if block:
                values[mode].append(round(elapsed, 3))
    negative_controls(engine, root / "reference")
    return {
        "playwright": version("playwright"),
        "checks_per_replay": ROWS,
        "medians_ms": {k: round(statistics.median(v), 3) for k, v in values.items()},
        "paired_ms": values,
        "controls": "changed selector refreshed, duplicates and incorrect text rejected",
    }


def main():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1000)
    try:
        engine.start()
        with tempfile.TemporaryDirectory() as folder:
            print(json.dumps(run(engine, Path(folder))))
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
