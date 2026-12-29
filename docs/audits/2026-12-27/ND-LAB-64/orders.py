"""Reuse ND-LAB-63 with identical step and request counts on both lab versions."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-63"))
import trial  # noqa: E402

MODES = ("old", "new")
CASES = 32
PAIRS = 6


def cell(root, name, mode, n, fault):
    original = trial.prepare

    def prepare(bench, fault):
        original(bench, fault)
        # This branch reads the fingerprint separately. Time only the verdict.
        bench.TEST = (
            bench.TEST.replace(
                "assert expression in (ex.engine._VISIBLE_VALUE_SAMPLE, ex.engine._VISIBLE_VALUE)",
                """if expression != ex.engine._VISIBLE_VALUE:
            return evaluate(locator, expression, *args, **kwargs)""",
            )
            .replace(
                "    def pause(page, gap):",
                """    page_evaluate = Page.evaluate
    def direct(page, expression, *args, **kwargs):
        if expression != getattr(ex.engine, "_VISIBLE_TEST_ID_VALUE", None):
            return page_evaluate(page, expression, *args, **kwargs)
        start = perf_counter_ns()
        result = page_evaluate(page, expression, *args, **kwargs)
        reads.append((perf_counter_ns() - start) // 1000)
        outcomes.append(result)
        return result

    def pause(page, gap):""",
            )
            .replace(
                'with patch.object(Locator, "evaluate_all", snapshot),',
                'with patch.object(Page,"evaluate",direct), patch.object(Locator, "evaluate_all", snapshot),',
            )
        )

    trial.prepare = prepare
    source = {"old": "634ca8d", "new": trial.ROOT}[mode]
    trial.cell(root, source, name, n, fault)


def series(root):
    times = {}
    for i in range(PAIRS):
        for mode in MODES[:: (-1 if i % 2 else 1)]:
            name = f"p{i}-{mode}"
            with (root / f"{name}.log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(root), name, mode, str(CASES), "clean"],
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                times[name] = time.perf_counter() - start
            print(name, round(times[name], 3), flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        cell(folder, sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
