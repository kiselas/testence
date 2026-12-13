"""Paired React search with one real input event, debounce and exact DOM postconditions."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

from . import react_latency
from .realtime_latency import percentile

SEARCH = Target("role", "searchbox")
TOTAL = Target("testid", "total")
EXPECTED = ["ember-04", "ember-30", "umber-20", "umber-46"]
VIEW = [
    {"testid": "total", "text": "4"},
    {"css": "tbody tr.skeleton", "count": 0},
    {"css": "tbody tr[data-key] td:first-child", "texts_any_order": EXPECTED},
]
# Independent observation, the corpus' existing simultaneous check. Run after
# either arm outside the timer too, so both must satisfy exactly the same state.
ORACLE = """() => {
    const total = document.querySelector('[data-testid="total"]');
    if (total?.innerText.trim() !== '4' || document.querySelector('tbody tr.skeleton')) return false;
    const cells = [...document.querySelectorAll('tbody tr[data-key] td:first-child')];
    if (!cells.every(cell => cell.getClientRects().length > 0)) return false;
    return JSON.stringify(cells.map(cell => cell.innerText.trim()).sort()) ===
           JSON.stringify(["ember-04", "ember-30", "umber-20", "umber-46"]);
}"""


def sample(engine, arm, variant, trial):
    engine.goto(f"/?defects={variant}&run=view-{trial}-{arm}-{time.time_ns()}")
    engine.expect_count(Target("css", "tbody tr[data-key]"), 10, timeout_ms=3000)
    engine.eval_js("""() => {
        window.inputCount = 0;
        document.querySelector('input[type=search]').addEventListener('input', () => window.inputCount++);
    }""")
    start = time.perf_counter()
    engine.fill(SEARCH, "mber")
    timed_out = False
    if arm == "sequential":
        engine.expect_text(TOTAL, "4", timeout_ms=3000)
        if not engine.wait_for_predicate_js(ORACLE, timeout_ms=3000):
            raise AssertionError("corpus predicate not satisfied")
    else:
        try:
            engine.wait_for_view(VIEW, timeout_ms=900 if arm == "control" else 3000)
        except AssertionError:
            if arm != "control":
                raise
            timed_out = True
    elapsed = (time.perf_counter() - start) * 1000
    exact = engine.eval_js(ORACLE)
    inputs, requests = engine.eval_js("""() => [window.inputCount,
        performance.getEntriesByType('resource').filter(entry => {
            const url = new URL(entry.name);
            return url.pathname === '/api/rows' && url.searchParams.get('search') === 'mber';
        }).length]""")
    if inputs != 1 or requests != (0 if variant == "D-40" else 1):
        raise AssertionError(f"unexpected {variant=} {inputs=} {requests=}")
    if timed_out != (arm == "control") or exact != (arm != "control"):
        raise AssertionError("wrong React view verdict")
    return {
        "arm": arm,
        "variant": variant or "normal",
        "trial": trial,
        "ms": round(elapsed, 3),
        "inputs": inputs,
        "requests": requests,
        "exact": exact,
        "timeout": timed_out,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sut", type=Path, default=react_latency.SUT)
    parser.add_argument("--port", type=int, default=8800)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    react_latency.SUT = args.sut.resolve()
    target = react_latency.start_target(args.port)
    if target is None:
        raise RuntimeError("port occupied, expected a private test server")
    rows = []
    result = {"schema": "testence/react-view/1", "samples": rows, "ok": False, "summary": {}}
    try:
        engine = PlaywrightCdpEngine(
            headed=False, debug_port=0, base_url=f"http://127.0.0.1:{args.port}"
        )
        engine.start()
        try:
            for i in range(args.pairs):
                for variant in ("", "C-10"):
                    arms = ("sequential", "view")
                    for arm in arms if i % 2 == 0 else arms[::-1]:
                        rows.append(sample(engine, arm, variant, i + 1))
            for variant in ("D-40", "D-44"):
                rows.append(sample(engine, "control", variant, 1))
            for variant in ("normal", "C-10"):
                result["summary"][variant] = {}
                for arm in ("sequential", "view"):
                    values = [r["ms"] for r in rows if r["variant"] == variant and r["arm"] == arm]
                    result["summary"][variant][arm] = {
                        "n": len(values),
                        "p50_ms": percentile(values, 0.5),
                        "p95_ms": percentile(values, 0.95),
                    }
            result["ok"] = True
        finally:
            engine.stop()
    finally:
        target.terminate()
        try:
            target.wait(timeout=5)
        except subprocess.TimeoutExpired:
            target.kill()
            target.wait()
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"]))


if __name__ == "__main__":
    main()
