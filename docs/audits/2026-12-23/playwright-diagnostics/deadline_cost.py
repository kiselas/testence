"""Interleaved 1000-test summary cost. No browser, test names or raw logs."""

import hashlib
import importlib.util
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

from testence import timing_waits
from testence.engine.playwright_cdp import _late_confirmation

BASE = "e5b1aa89b272ca1f1a574fa8090cc604a964dfef"
SIZE = 1000
OPS = ("expect_visible", "expect_text", "expect_value", "expect_hidden")


def baseline(folder):
    # Pin the local control source to this measurement's parent.
    data = subprocess.check_output(["git", "show", BASE + ":src/testence/timing_waits.py"])
    path = folder / "old_waits.py"
    with path.open("xb") as writer:
        writer.write(data)
    print("base", BASE, hashlib.sha256(data).hexdigest())
    spec = importlib.util.spec_from_file_location("testence._old_waits", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def once(module):
    candidate = module is timing_waits
    start = time.perf_counter_ns()
    lines = []
    for i in range(SIZE):
        ledger = []
        for j in range(24):
            # One at 90%, one at 99% and one late reply per test.
            ms = (900, 990, 1001)[j] if j < 3 else 3 + i % 10
            row = dict(op=OPS[j % 4], detail="synthetic", ms=ms)
            received = ms / 1000
            late = _late_confirmation(row, 1000, 1.0, received) if candidate else received > 1.0
            row["ok"] = not late
            ledger.append(row)
        payload = dict(
            ops=len(ledger),
            waited_ms=sum(e["ms"] for e in ledger),
            by_op=module.summarize_operations(ledger),
            top=sorted(ledger, key=lambda e: -e["ms"])[:5],
        )
        lines.append(json.dumps(payload, separators=(",", ":")))
    middle = time.perf_counter_ns()
    parsed = []
    for line in lines:
        sample = module.WaitOutcomes()
        sample.observe(json.loads(line))
        parsed.append(sample)
    summary = module.wait_row(parsed, complete=True)
    by_test = [module.wait_row([sample], complete=True) for sample in parsed]
    end = time.perf_counter_ns()
    assert summary["ok"]["n"] == 23 * SIZE and summary["failed"]["n"] == SIZE
    if candidate:
        deadlines = summary.pop("deadlines")
        assert sum(row["near"] for row in deadlines.values()) == 2 * SIZE
        assert sum(row["measured"] for row in deadlines.values()) == 23 * SIZE
        for test in by_test:
            assert test.pop("deadlines")["expect_visible"]["remaining_ms"] == 100
    return ((middle - start) / 1e6, (end - middle) / 1e6, sum(map(len, lines))), (summary, by_test)


def main(folder):
    if not __debug__:
        raise RuntimeError("Enable assertions for the paired comparison")
    folder.mkdir()
    modules = baseline(folder), timing_waits
    samples = [[], []]
    for pair in range(10):
        results = []
        for i in (0, 1) if pair % 2 == 0 else (1, 0):
            costs, outcomes = once(modules[i])
            results.append(outcomes)
            samples[i].append(costs)
        assert results[0] == results[1]
    with (folder / "pairs.json").open("x", encoding="utf-8") as writer:
        json.dump(samples, writer)
    for k, label in enumerate(("write ms", "read ms", "bytes")):
        old, new = ([row[k] for row in arm] for arm in samples)
        print(
            label,
            statistics.median(old),
            statistics.median(new),
            "median paired delta",
            statistics.median(b - a for a, b in zip(old, new, strict=True)),
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
