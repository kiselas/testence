"""Paired Chromium probe of adapter and bound Actions assertions, without network I/O."""

from __future__ import annotations

import json
import math
import platform
import statistics
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from testence.dsl import Actions, StepFailed  # noqa: E402
from testence.engine import Target  # noqa: E402
from testence.engine.playwright_cdp import PlaywrightCdpEngine  # noqa: E402
from testence.evidence import EvidenceWriter  # noqa: E402

PAGE = """<!doctype html><div id="count">4</div>
<div id="hidden" style="width:100px;height:20px"><span hidden>4</span></div>
<div class="dupe">4</div><div class="dupe">4</div>"""
COUNT = Target("css", "#count")
DELAY = """() => {
    const node = document.querySelector('#count');
    node.textContent = '48';
    setTimeout(() => { node.textContent = '4'; }, 35);
}"""


def distribution(samples):
    return {
        "n": len(samples),
        "p50": round(statistics.median(samples), 2),
        "p95": round(sorted(samples)[math.ceil(len(samples) * 0.95) - 1], 2),
    }


def check(path, kind, target, key):
    binding = {"claim_id": "counter", "assertion_id": key} if isinstance(path, Actions) else {}
    if kind == "visible":
        path.expect_visible(target, **binding)
    else:
        path.expect_text(target, "4", **binding)


def controls(path):
    for selector, error, message in (
        ("#hidden", AssertionError, "expected text '4' exactly"),
        (".dupe", PlaywrightError, "strict mode violation"),
    ):
        try:
            check(path, "text", Target("css", selector), f"counter.{selector[1:]}")
        except StepFailed if isinstance(path, Actions) else error as exc:
            cause = exc.__cause__ if isinstance(path, Actions) else exc
            if not isinstance(cause, error) or message not in str(cause):
                raise
        else:
            raise AssertionError(f"false success on {selector}")


def measure(engine, actions):
    page = engine._require_page()
    page.set_content(PAGE)
    result = {}
    paths = {"engine": engine, "actions": actions}
    for kind in ("visible", "text", "delayed"):
        samples = {key: [] for key in paths}
        for i in range(17):
            for j, key in enumerate(("engine", "actions", "actions", "engine")):
                if kind == "delayed":
                    page.evaluate(DELAY)
                start = time.perf_counter()
                check(paths[key], kind, COUNT, f"counter.{kind}-{i}-{j}")
                elapsed = (time.perf_counter() - start) * 1000
                if kind == "delayed" and page.inner_text("#count") != "4":
                    raise AssertionError("matched a transient count")
                if i:
                    samples[key].append(elapsed)
        result[kind] = {key: distribution(values) for key, values in samples.items()}
    for path in paths.values():
        controls(path)
    return result


def main():
    engine = PlaywrightCdpEngine(
        base_url="http://127.0.0.1", headed=False, debug_port=0, timeout_ms=1000
    )
    try:
        engine.start()
        with tempfile.TemporaryDirectory() as directory:
            writer = EvidenceWriter(Path(directory), worker="")
            try:
                results = measure(engine, Actions(engine, writer, "assertion-latency"))
            finally:
                writer.close()
        print(
            json.dumps(
                {
                    "python": platform.python_version(),
                    "playwright": version("playwright"),
                    "ms": results,
                    "controls": "both paths rejected hidden text and duplicate matches",
                },
                indent=2,
            )
        )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
