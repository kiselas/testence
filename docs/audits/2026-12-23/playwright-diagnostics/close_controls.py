"""Local Chromium controls. Use only a newly created output directory."""

import sys
from copy import deepcopy
from pathlib import Path

from bundle_compare import load
from close_compare import STEPS, audit, split
from close_probe import observe
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def check_corruption(folder):
    node = load(folder / "node.json")
    host = load(folder / "host.json")
    changes = []
    for key in ("exit", "driver", "profile.removed", "artifacts.removed"):
        broken = deepcopy(node)
        next(row for row in broken if row[0] == key)[0] = "abnormal"
        changes.append((broken, host))
    for index, count in ((1, 2), (2, 1)):
        leaked = deepcopy(host)
        leaked[index][3] = count
        changes.append((node, leaked))
    shortened = deepcopy(host)
    shortened[1][1] = 1
    changes.extend([(node, shortened), (node[:-1], host), (node + node[-1:], host)])
    for altered, jobs in changes:
        try:
            split(altered, jobs)
        except AssertionError:
            continue
        raise AssertionError("Corruption accepted")
    print("rejected", len(changes))


def run(folder, delay):
    folder.mkdir()
    engine = PlaywrightCdpEngine(headed=False)
    original = None
    target = Target("css", "#result")
    try:
        with observe(folder, delay):
            engine.start()
            try:
                engine._page.set_content("<h1>Ready</h1><p id=result hidden>Saved</p>")
                engine.expect_visible(Target("css", "h1"))
                try:
                    engine.expect_visible(target, timeout_ms=150)
                except AssertionError as error:
                    original = error
                    raise
            finally:
                engine.stop()
    except AssertionError as failure:
        assert original is failure and target.describe() in str(failure)
        assert isinstance(failure.__cause__, PlaywrightTimeout)
    else:
        raise AssertionError("Hidden result accepted")
    waits = engine.wait_ledger()
    assert [w["ok"] for w in waits if w["op"] == "expect_visible"] == [True, False]
    assert not any(w["op"] == "close.deadline_exceeded" for w in waits)
    ledger = [(w["op"], w["ms"], w["ok"]) for w in waits if w["op"] in STEPS]
    spans = audit(folder, ledger)
    if delay != "none":
        segment = {"dispatch": "dispatch", "profile": "cleanup"}[delay]
        assert spans[segment] >= 395_000_000
        assert max(("dispatch", "exit", "pipes", "cleanup", "residual"), key=spans.get) == segment
    check_corruption(folder)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    root.mkdir()
    for i, control in enumerate(("none", "dispatch", "profile", "profile", "dispatch", "none")):
        run(root / f"{i}-{control}", control)
