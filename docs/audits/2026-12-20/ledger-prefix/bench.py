"""Paired offline benchmark. Only load a trusted local copy of the old reference backend."""

import argparse
import gc
import importlib.util
import json
import runpy
import statistics
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

from testence import kernels
from testence.comparison import compare_runs
from testence.kernels import reference


def load_baseline(path):
    spec = importlib.util.spec_from_file_location("testence.kernels.old_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.parse_ledger


def compare(paths, parse):
    with patch.object(reference, "parse_ledger", parse):
        return json.dumps(compare_runs(*paths), separators=(",", ":"))


def exact(rows):
    for row in rows:
        yield json.dumps(row, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def verify(paths, parsers):
    for path in paths:
        raw = (path / "run.jsonl").read_bytes()
        left, right = (p(raw) for p in parsers)
        assert len(left) == len(right) > 0
        # Include key order, types and data outside the comparison report.
        for i, (before, after) in enumerate(zip(exact(left), exact(right), strict=True)):
            if before != after:
                raise AssertionError(f"changed event {i + 1}")
        print(path.name, len(raw), len(left), "exact")
        del raw, left, right
    a, b = (compare(paths, parse) for parse in parsers)
    assert a == b and json.loads(b)["counts"]["lost_required"] == 25
    print("full report exact")


def bench(operation, parsers, reverse):
    for parse in parsers:
        operation(parse)
    samples = [[], []]
    for i in range(9):
        for arm in (1, 0) if (i % 2) ^ reverse else (0, 1):
            gc.collect()
            start = time.perf_counter_ns()
            operation(parsers[arm])
            samples[arm].append(round((time.perf_counter_ns() - start) / 1e6, 1))
    for label, series in zip(("baseline", "candidate"), samples, strict=True):
        print(label, series, "median ms", statistics.median(series))
    gains = [100 * (1 - b / a) for a, b in zip(*samples, strict=True)]
    print(
        "paired median %",
        round(statistics.median(gains), 2),
        "faster",
        sum(v > 0 for v in gains),
        "/9",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("mode", choices=["verify", "memory", "kernel", "compare", "legacy"])
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if kernels.backend is not reference:
        parser.error("set TESTENCE_KERNELS=reference")
    paths = [args.runs / name for name in ("nd058-214", "nd058-212")]
    parsers = (load_baseline(args.baseline), reference.parse_ledger)
    if args.mode == "legacy":
        synthetic = runpy.run_path(str(Path(__file__).resolve().parents[4] / "bench/kernels.py"))
        raw = synthetic["_synth_ledger"](runs=200, events_per_run=400)
        bench(lambda p: p(raw), parsers, args.reverse)
    elif args.mode == "verify":
        verify(paths, parsers)
    elif args.mode == "compare":
        bench(lambda p: compare(paths, p), parsers, args.reverse)
    elif args.mode == "memory":
        for path in paths:
            raw = (path / "run.jsonl").read_bytes()
            for parse in parsers:
                gc.collect()
                tracemalloc.start()
                rows = parse(raw)
                current, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                print(path.name, parse.__module__, len(rows), "retained", current, "peak", peak)
                del rows
    else:
        data = [(path / "run.jsonl").read_bytes() for path in paths]

        def parse_pair(parse):
            for raw in data:
                parse(raw)

        bench(parse_pair, parsers, args.reverse)


if __name__ == "__main__":
    main()
