"""Exercise the same public workflow with previous and current diagnostics on one browser."""

import argparse
import importlib.util
import json
import runpy
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine

ROOT = Path(__file__).resolve().parents[4]
CORPUS = ROOT / "docs/audits/2026-12-21/visibility-window"
sys.path.insert(0, str(CORPUS))
exercise = runpy.run_path(str(CORPUS / "row_actions.py"))["exercise"]


def prior():
    data = subprocess.check_output(
        ["git", "-C", str(ROOT), "show", "d823ef3:src/testence/engine/playwright_cdp.py"]
    )
    name = "testence.engine.previous_diagnostics"
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "previous.py"
        path.write_bytes(data)
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {name: mod}):
            spec.loader.exec_module(mod)
        return mod.PlaywrightCdpEngine


@contextmanager
def mode(browser, previous, arm):
    if arm:
        yield
        return
    if previous is None:
        with patch.object(outcome_snapshot, "scoped_row", lambda *_: None):
            yield
        return
    with patch.multiple(
        browser,
        element_fingerprint=previous.element_fingerprint.__get__(browser),
        describe_matches=previous.describe_matches.__get__(browser),
        _DIRECT_FINGERPRINT=previous._DIRECT_FINGERPRINT,
    ):
        yield


def measure(browser, previous, pairs, reverse, stream):
    page = browser.native_page()
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable", {"timeDomain": "threadTicks"})

    def cycle(n, pos, change="replace"):
        name = "within" if previous is None else "combined"
        return exercise(browser, page, cdp, n, pos, name, change)

    for arm in (0, 1):
        with mode(browser, previous, arm):
            for change in ("replace", "neighbor", "duplicate", "two_states"):
                cycle(4, 1, change)
                print("control", arm, change, "OK", flush=True)

    def series(label, fn):
        values = []
        for i in range(-1, pairs):
            order = (i + int(reverse)) % 2
            arms = [None, None]
            for arm in (order, 1 - order):
                with mode(browser, previous, arm):
                    arms[arm] = fn(i)
            if i >= 0:
                values.append(arms)
                print(
                    json.dumps(dict(case=label, i=i, first=order, arms=arms)),
                    file=stream,
                    flush=True,
                )
        for k in range(len(values[0][0])):
            a, b = ([pair[arm][k] for pair in values] for arm in (0, 1))
            print(
                label,
                k,
                round(median(a), 3),
                round(median(b), 3),
                sum(left > right for left, right in zip(a, b, strict=True)),
                flush=True,
            )

    for n in (1000, 50) if reverse else (50, 1000):
        series(f"refresh-{n}", lambda i: cycle(n, (0, n // 2, n - 1)[i % 3]))

    if previous is None:
        return

    page.set_content("""<main aria-label="Group">
        <button data-testid="focus" id="one">Save</button>
        <button>Save</button><button>Save</button><button>Save</button></main>""")
    role = Target("role", "button", name="Save")
    owner = Target("role", "main", name="Group")
    targets = [
        role,
        Target("role", "button", name="Save", within=owner),
        Target("css", "main > button:first-child"),
        Target("testid", "focus"),
    ]
    ref = browser._locate(role).evaluate_all(browser._FIRST_FINGERPRINT)
    assert ref["id"] == "one"

    def read(_):
        start = perf_counter_ns()
        for target in targets:
            assert browser.element_fingerprint(target) == ref
        second = perf_counter_ns()
        result = browser.describe_matches(role)
        assert "4 elements match (nth=0: 'Save', nth=1: 'Save', nth=2: 'Save', ...)" in result
        return [(second - start) / 1e6, (perf_counter_ns() - second) / 1e6]

    series("diagnostics", read)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--within", action="store_true")
    args = parser.parse_args()
    old = None if args.within else prior()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=2000)
    try:
        with args.out.open("x", encoding="utf-8") as file:
            engine.start()
            measure(engine, old, args.pairs, args.reverse, file)
    finally:
        engine.stop()
