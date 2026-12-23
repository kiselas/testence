"""Bound Python instrumentation cost with two isolated ledgers, no browser or network."""

import argparse
import json
import statistics
import time
from types import SimpleNamespace

from testence.dsl.steps import Actions
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.timing_waits import summarize_operations

# Only the counts are from the two journals. Order and context switches are synthetic.
PRIMARY = ("click",) * 1534 + ("fill",) * 535
SECONDARY = [(12, 2), (11, 2), (19, 6), (26, 7), (2, 0), (7, 0), (5, 2)]
BATCHES = [("click",) * n + ("fill",) * m for n, m in SECONDARY]
TOTAL = len(PRIMARY) + sum(map(len, BATCHES))


def once(mode, baseline):
    main, guest = PlaywrightCdpEngine(), PlaywrightCdpEngine()
    actions = Actions(main, SimpleNamespace(emit=lambda *a, **k: None), "pair")
    extra = []
    if not baseline:
        actions._secondary_waits = (main, extra)
    chunks = [PRIMARY, *BATCHES]
    start = time.perf_counter_ns()
    for i, batch in enumerate(chunks):
        use_guest = mode == "secondary" or (mode == "mixed" and i > 0)
        engine = guest if use_guest else main
        actions.engine = engine
        for op in batch:
            with actions.step(op), engine._measure(op, "private" if use_guest else ""):
                pass
        guest.reset_taps()
    entries = main.wait_ledger()
    entries.extend(extra)
    groups = summarize_operations(entries)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    expected = {"click": 1616, "fill": 554}
    if baseline and mode != "primary":
        expected = {"click": 1534, "fill": 535} if mode == "mixed" else {}
    assert {name: group["n"] for name, group in groups.items()} == expected
    assert all(row["ok"] and "private" not in row["detail"] for row in entries)
    return elapsed, len(entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    modes = ["primary", "mixed", "secondary"]
    results = {mode: [] for mode in modes}
    captured = {}
    for i in range(14):
        for mode in modes if i % 2 == 0 else reversed(modes):
            elapsed, captured[mode] = once(mode, args.baseline)
            if i >= 2:
                results[mode].append(round(elapsed, 3))
    for mode, samples in results.items():
        print(
            json.dumps(
                {
                    "mode": mode,
                    "calls": TOTAL,
                    "captured": captured[mode],
                    "ms": statistics.median(samples),
                    "samples": samples,
                }
            )
        )
