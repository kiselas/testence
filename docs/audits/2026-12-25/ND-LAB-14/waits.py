"""Interleave first-read schedules. Keep every locator, assertion and live read."""

import argparse
import json
import os
import runpy
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from unittest.mock import patch

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine import playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

# Reproduce the rejected pilot in the audit process only.
if os.getenv("ND_LAB_PILOT") == "100":
    playwright_cdp._ROW_TEXT_WINDOWS = (100, 100, 100)
WINDOW = playwright_cdp._ROW_TEXT_WINDOWS[0]

base = Path(__file__).resolve().parents[2] / "2026-12-23/ND-LAB-10"
replay = runpy.run_path(str(base / "repeated.py"))
exercise = runpy.run_path(str(base / "cycle.py"))["exercise"]
original = replay["prior"]["trial"]


@contextmanager
def schedule(engine, arm):
    windows = []
    wait = engine._wait_for_visibility
    probe = engine._wait_for_node

    def choose(*args, **kwargs):
        if not arm and "row_text" in kwargs:
            kwargs["row_text"] = False
        return wait(*args, **kwargs)

    def track(locator, state, ms, *, text):
        if not text:
            return probe(locator, state, ms, text=text)
        start = time.perf_counter_ns()
        outcome = "ok"
        try:
            return probe(locator, state, ms, text=text)
        except PlaywrightTimeoutError:
            outcome = "timeout"
            raise
        except Exception:
            outcome = "error"
            raise
        finally:
            windows.append([ms, outcome, round((time.perf_counter_ns() - start) / 1e6, 3)])

    with (
        patch.object(engine, "_wait_for_visibility", choose),
        patch.object(engine, "_wait_for_node", track),
    ):
        yield windows


def trial(engine, writer, page, url, target, case, variant, arm):
    with schedule(engine, arm) as windows:
        times, fp = original(engine, writer, page, url, target, case, variant, True)
    assert windows[0][0] == (WINDOW if arm else 15) and windows[-1][1] == "ok", windows
    return {**times, "windows": windows}, fp


def refresh(path, n, reverse):
    engine = PlaywrightCdpEngine(headed=False, timeout_ms=2000, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        cdp = page.context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})

        def run(arm, size, pos, mode="replace"):
            with schedule(engine, arm) as windows:
                try:
                    elapsed, work = exercise(engine, page, cdp, size, pos, "combined", mode)
                except Exception:
                    print("failed", arm, size, pos, mode, windows, flush=True)
                    raise
            assert windows[0][0] == (WINDOW if arm else 15)
            return dict(ms=elapsed, task=work, windows=windows)

        for arm in (0, 1):
            for mode in ("replace", "neighbor", "duplicate", "two_states"):
                run(arm, 4, 1, mode)
                print("control", arm, mode, "ok", flush=True)
        with path.open("x", encoding="utf-8") as stream:
            for size in (1000, 50) if reverse else (50, 1000):
                group = []
                for i in range(n):
                    pos = (0, size // 2, size - 1)[i % 3]
                    first = (i + reverse) % 2
                    arms = [None, None]
                    for arm in (first, 1 - first):
                        arms[arm] = run(arm, size, pos)
                    group.append(arms)
                    print(
                        json.dumps(dict(size=size, pos=pos, first=first, arms=arms)),
                        file=stream,
                        flush=True,
                    )
                for key in ("ms", "task"):
                    print(
                        size,
                        key,
                        *(round(median(r[arm][key] for r in group), 2) for arm in (0, 1)),
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if args.refresh:
        refresh(args.out.resolve(), args.pairs, args.reverse)
    else:
        replay["prior"]["trial"] = trial
        replay["main"](args.out.resolve(), args.pairs, args.reverse)
