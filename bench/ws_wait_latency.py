"""Measure real driver deadlines and wrong-record matches against a loopback socket.

Run from the checkout with python -m bench.ws_wait_latency. --deadlines-only
also works with the parent version of the engine on PYTHONPATH.
"""

from __future__ import annotations

import argparse
import json
import platform
import threading
import time
from pathlib import Path
from typing import Any

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from tests.ws_app import WsApp

from .realtime_latency import percentile


def summary(values):
    return {"n": len(values), "p50_ms": percentile(values, 0.5), "p95_ms": percentile(values, 0.95)}


def deadlines(engine, repeats, budget):
    timings: dict[str, list[float]] = {"request": [], "response": [], "ws": []}
    for _ in range(repeats):
        for name, samples in timings.items():
            wait = getattr(engine, f"wait_for_{name}")
            start = time.perf_counter()
            match = wait("/never-issued", timeout_ms=budget)
            elapsed = (time.perf_counter() - start) * 1000
            if match or elapsed < budget:
                raise AssertionError(f"{name} returned early at {elapsed}ms")
            samples.append(round(elapsed, 3))
    return {
        "timeout_ms": budget,
        "observed_ms": timings,
        "summary": {name: summary(values) for name, values in timings.items()},
    }


def updates(engine, app, repeats):
    from testence.engine.ws_match import WsMatch

    rows = []
    for trial in range(repeats):
        delay = (20, 80, 150)[trial % 3]
        key = 10 + trial
        mark = engine.ws_mark()
        matcher = WsMatch(path="/raw-ws", fields={"type": "updated", "id": key})
        wanted = json.dumps({"type": "updated", "id": key})
        other = json.dumps({"type": "updated", "id": key * 10 + 1})
        start = time.perf_counter()
        if app.push(other) != 1:
            raise AssertionError("expected one subscriber")
        timer = threading.Timer(delay / 1000, app.push, args=(wanted,))
        timer.start()
        try:
            naive = engine.wait_for_ws("updated", since=mark, timeout_ms=2000)
            first = (time.perf_counter() - start) * 1000
            exact = engine.wait_for_ws(matcher, since=mark, timeout_ms=2000)
            end = (time.perf_counter() - start) * 1000
        finally:
            timer.join()
        rows.append(
            {
                "delay_ms": delay,
                "substring_ms": round(first, 3),
                "typed_ms": round(end, 3),
                "substring_wrong": naive is not None and naive["payload"] == other,
                "typed_correct": exact is not None and exact["payload"] == wanted,
            }
        )
    return {
        "samples": rows,
        "typed": summary([row["typed_ms"] for row in rows]),
        "substring_wrong": sum(row["substring_wrong"] for row in rows),
        "typed_correct": sum(row["typed_correct"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--budget", type=int, default=120)
    parser.add_argument("--deadlines-only", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1 or args.budget < 1:
        parser.error("repeats and budget must be positive")
    result: dict[str, Any] = {
        "schema": "testence/ws-wait-latency/1",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "ok": False,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    try:
        with WsApp() as app:
            engine = PlaywrightCdpEngine(headed=False, debug_port=0)
            engine.start()
            try:
                engine.goto(app.base_url + "/raw")
                app.wait_for_clients(1)
                result["deadlines"] = deadlines(engine, args.repeats, args.budget)
                if not args.deadlines_only:
                    result["updates"] = updates(engine, app, args.repeats)
                    if (
                        result["updates"]["typed_correct"] != args.repeats
                        or result["updates"]["substring_wrong"] != args.repeats
                    ):
                        raise AssertionError("unexpected frame selection")
                    waits = [r for r in engine.wait_ledger() if r["op"] == "wait_for_ws"]
                    expected = [False] * args.repeats + [True] * (2 * args.repeats)
                    if len(waits) != len(expected) or any(
                        row.get("ok") is not ok for row, ok in zip(waits, expected, strict=True)
                    ):
                        raise AssertionError("missing or misclassified WebSocket wait")
                    result["ws_waits"] = {"failed": args.repeats, "ok": 2 * args.repeats}
                result["ok"] = True
            finally:
                engine.stop()
    finally:
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["deadlines"]["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
