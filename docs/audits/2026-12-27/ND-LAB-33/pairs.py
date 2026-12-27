"""Compare two named isolated selectors without using page state to switch implementations."""

import json
import runpy
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from testence.engine import Target, playwright_cdp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-30"))
import report_times as checks  # noqa: E402

capture = checks.beats.capture
cycle = checks.cycle
clock = capture.clock
KEYS = ("testence_first", "testence_other")


def register(engine, versions):
    for key, script in zip(KEYS, versions, strict=True):
        engine._pw.selectors.register(key, script, content_script=True)
    return engine.native_page()


def fixture(page, engine, size, check):
    """Fixed document, changed input, then replacement document. No save claimed here."""
    previous = None
    for stage in ("ready", "changed", "navigated"):
        if stage != "changed":
            page.goto("about:blank")
            page.set_content((cycle.form.form(size, 0, "ok") + cycle.EXTRA).decode())
            page.evaluate("window.documentToken=performance.timeOrigin")
            start = page.evaluate("window.documentToken")
            if stage == "navigated":
                assert start != previous
            previous = start
        if stage == "ready":
            page.locator("#unit0").fill("box 0 1 ok")
        for direction, i, first in cycle.schedule(True):
            value = "box 0 1 ok"
            if stage != "ready":
                value = f"box {direction} {i + 1} {stage}"
                if stage == "navigated":
                    page.goto("about:blank")
                    page.set_content((cycle.form.form(size, 0, "ok") + cycle.EXTRA).decode())
                    stamp = page.evaluate("performance.timeOrigin")
                    assert stamp != previous
                    previous = stamp
                page.locator("#unit0").fill(value)
            for arm in (first, 1 - first):
                case = f"{stage}-{direction}-{i}-{arm}"
                with check(engine, case, arm, i, stage):
                    for k in range(30):
                        engine.expect_text(Target("css", f"#preview{k}"), f"{k} {value}")
            assert page.evaluate("window.audit.at(-1)") == ["unit0", True]
            assert page.evaluate("performance.timeOrigin") == previous


def measure(root, label, mode, reverse, size, live):
    current = playwright_cdp.SELECTOR
    original = runpy.run_path(str(root / "base.py"))["SELECTOR"]
    assert original != current
    versions = (original, current) if mode == "ab" else (current, current)
    cases = {}
    native = playwright_cdp.wait_text_candidate
    page = None

    @contextmanager
    def check(engine, name, arm, i, stage):
        key = KEYS[arm ^ reverse]
        assert name not in cases
        reads = []
        verify = engine.expect_text
        active = None

        def route(locator, timeout_ms):
            # Replace only the three selector-engine prefixes for our synthetic
            # CSS candidates. The original filter and Playwright wait stay intact.
            expr = locator._impl_obj._selector
            assert expr.count("testence_rendered=") == 3
            changed = expr.replace("testence_rendered=", key + "=")
            if active is not None:
                assert active["target"] + " " in changed
                active["dispatches"] += 1
            return native(page.locator(changed), timeout_ms)

        def observed(target, text, *args, **kw):
            nonlocal active
            if not target.value.startswith("#preview"):
                return verify(target, text, *args, **kw)
            assert target.kind == "css" and kw.get("exact", True) is True
            active = dict(target=target.value, dispatches=0)
            active["start"] = clock()
            result = verify(target, text, *args, **kw)
            active["end"] = clock()
            assert active["dispatches"] >= 1
            reads.append(active)
            active = None
            return result

        with (
            patch.object(engine, "expect_text", observed),
            patch.object(playwright_cdp, "wait_text_candidate", route),
        ):
            yield
        assert [r["target"] for r in reads] == [f"#preview{k}" for k in range(30)]
        cases[name] = dict(stage=stage, i=i, arm=arm, version=arm ^ reverse, key=key, reads=reads)

    real_measure = checks.browser.measure
    run = cycle.run

    def timed(context, direction, i, arm, fault):
        nonlocal page
        if page is None:
            page = register(context[0], versions)
        name = f"{fault}-{direction}-{i}-{arm}"
        with check(context[0], name, arm, i, "save" if fault == "ok" else fault):
            row = run(context, direction, i, arm, fault)
        row["variant"] = arm ^ reverse
        return row

    def bench(path, tables, n, bound):
        nonlocal page
        if live:
            with patch.object(cycle, "run", timed):
                real_measure(path, tables, n, bound)
            checks.receipts.challenge(path)
        else:
            path.mkdir(exist_ok=False)
            engine = cycle.form.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
            try:
                engine.start()
                page = register(engine, versions)
                fixture(page, engine, size, check)
            finally:
                engine.stop()

    table = checks.browser.rules._ORDINARY_FIELDS
    with (
        patch.object(checks.browser, "measure", bench),
        patch.object(checks.browser, "prepare", return_value=(table, table)),
    ):
        capture.capture(root, label, size, False, live)
    with (root / label / "reads.json").open("x", encoding="utf-8") as file:
        json.dump(dict(mode=mode, reverse=reverse, size=size, live=live, cases=cases), file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    label, mode, reverse, size, kind = sys.argv[2:]
    assert (
        mode in ("aa", "ab")
        and reverse in ("0", "1")
        and size in ("2", "100")
        and kind in ("save", "read")
    )
    measure(root, label, mode, int(reverse), int(size), kind == "save")
