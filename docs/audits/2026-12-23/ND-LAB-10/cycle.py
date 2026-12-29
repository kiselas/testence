"""Run the S8-146 complete refresh workflow in both diagnostic modes."""

import argparse
import json
import runpy
import sys
from contextlib import nullcontext
from pathlib import Path
from statistics import median
from unittest.mock import patch

from testence.engine import outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine

original = Path(__file__).resolve().parents[2] / "2026-12-21/visibility-window"
sys.path.insert(0, str(original))
exercise = runpy.run_path(str(original / "row_actions.py"))["exercise"]


def main(path, pairs, reverse):
    engine = PlaywrightCdpEngine(headed=False, timeout_ms=2000, debug_port=0)
    native = outcome_snapshot.fingerprint

    def baseline(page, locator, css=None):
        return native(page, locator)

    try:
        engine.start()
        page = engine.native_page()
        cdp = page.context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})

        def run(arm, n, position, mode="replace"):
            with (
                patch.object(outcome_snapshot, "fingerprint", baseline)
                if arm == 0
                else nullcontext()
            ):
                return exercise(engine, page, cdp, n, position, "combined", mode)

        for arm in (0, 1):
            for mode in ("replace", "neighbor", "duplicate", "two_states"):
                run(arm, 4, 1, mode)
                print("control", arm, mode, "OK", flush=True)
        with path.open("x", encoding="utf-8") as stream:
            for n in (1000, 50) if reverse else (50, 1000):
                rows = []
                for i in range(pairs):
                    position = (0, n // 2, n - 1)[i % 3]
                    first = (i + reverse) % 2
                    arms = [None, None]
                    for arm in (first, 1 - first):
                        elapsed, work = run(arm, n, position)
                        arms[arm] = {"ms": elapsed, "task": work}
                    rows.append(arms)
                    print(
                        json.dumps(dict(n=n, pos=position, first=first, arms=arms)),
                        file=stream,
                        flush=True,
                    )
                for key in ("ms", "task"):
                    print(
                        n,
                        key,
                        *(round(median(row[i][key] for row in rows), 2) for i in (0, 1)),
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.out, args.pairs, args.reverse)
