"""Interleave three schedules on complete refreshes without changing driver code."""

import json
import runpy
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from unittest.mock import patch

from testence.engine import playwright_cdp

lab = runpy.run_path(str(Path(__file__).resolve().parents[2] / "2026-12-25/ND-LAB-14/waits.py"))
options = [(99, 200, 250), (99, 200, 245), (99, 240, 245)]


def main(path):
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, timeout_ms=2000, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        cdp = page.context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        with path.open("x", encoding="utf-8") as stream:
            for size, rounds in ((50, 3), (1000, 1)):
                rows = []
                for block in range(rounds):
                    for i, order in enumerate(permutations(range(3))):
                        pos = (0, size // 2, size - 1)[(i + block) % 3]
                        arms = [None] * 3
                        for arm in order:
                            with (
                                patch.object(playwright_cdp, "_ROW_TEXT_WINDOWS", options[arm]),
                                lab["schedule"](engine, 1) as windows,
                            ):
                                elapsed, work = lab["exercise"](
                                    engine, page, cdp, size, pos, "combined", "replace"
                                )
                            arms[arm] = dict(ms=elapsed, task=work, windows=windows)
                        rows.append(arms)
                        print(
                            json.dumps(dict(size=size, pos=pos, order=order, arms=arms)),
                            file=stream,
                            flush=True,
                        )
                for key in ("ms", "task"):
                    for i in range(3):
                        times = [r[i][key] for r in rows]
                        print(
                            size, key, i, round(median(times), 2), round(sum(times), 2), flush=True
                        )
    finally:
        engine.stop()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
