"""Alternate two source roots in fresh processes. No ledger contents in the output."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tracemalloc
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns


def sample(root: Path, folder: Path, trace: bool) -> dict:
    from testence.evidence import reader
    from testence.export import LoadedRun

    if not Path(reader.__file__).resolve().is_relative_to(root.resolve()):
        raise RuntimeError("wrong source tree")
    if trace:
        tracemalloc.start()
    start = perf_counter_ns()
    rows = reader.read_run_ledgers(folder)
    read = perf_counter_ns()
    peak = tracemalloc.get_traced_memory()[1] if trace else None
    run = LoadedRun.from_events(rows, folder)
    end = perf_counter_ns()
    high = tracemalloc.get_traced_memory()[1] if trace else None
    if trace:
        tracemalloc.stop()
    if run.integrity_errors:
        raise ValueError("unexpected damage")
    digest = hashlib.sha256()
    for event in run.events:
        digest.update(json.dumps(event, sort_keys=True, allow_nan=False).encode("ascii") + b"\n")
    return {
        "read_ms": round((read - start) / 1e6, 3),
        "model_ms": round((end - start) / 1e6, 3),
        "peak": [peak, high],
        "projection": [len(rows), digest.hexdigest(), Counter(t.assurance for t in run.tests)],
    }


def compare(old: Path, new: Path, folder: Path, pairs: int) -> dict:
    readings: list[list[dict]] = []
    baseline = None
    for i in range(pairs + 3):
        trace = i == pairs + 2
        samples = []
        for source in (new, old) if i % 2 else (old, new):
            output = subprocess.check_output(
                [sys.executable, __file__, "sample", str(source), str(folder), str(int(trace))],
                env={**os.environ, "PYTHONPATH": str(source), "TESTENCE_KERNELS": "reference"},
            )
            row = json.loads(output)
            if baseline is None:
                baseline = row["projection"]
            if row["projection"] != baseline:
                raise ValueError("different projection")
            samples.append(row)
        if i >= 2:
            readings.append(samples[::-1] if i % 2 else samples)
    peaks = [s["peak"] for s in readings.pop()]
    output_rows = {}
    for key in ("read_ms", "model_ms"):
        raw = [[pair[0][key], pair[1][key]] for pair in readings]
        before, after = (median(row[j] for row in raw) for j in (0, 1))
        output_rows[key] = {
            "pairs": raw,
            "medians": [before, after],
            "reduction_pct": round((1 - after / before) * 100, 2),
        }
    return {"projection": baseline, "peak_bytes": peaks, **output_rows}


if __name__ == "__main__":
    mode, a, b, c, *args = sys.argv[1:]
    if mode == "sample":
        print(json.dumps(sample(Path(a), Path(b), bool(int(c)))))
    else:
        print(json.dumps(compare(Path(a), Path(b), Path(c), int(args[0]))))
