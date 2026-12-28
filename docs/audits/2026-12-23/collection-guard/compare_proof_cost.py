"""Alternate two versions of comparison.py on the same pair of synthetic archives."""

import argparse
import gc
import importlib.util
import io
import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

from testence import comparison, variant_comparison
from testence.cli import main as cli


def load_baseline(path):
    spec = importlib.util.spec_from_file_location("testence._prior_compare_proof", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert hasattr(comparison, "_UiPath") and not hasattr(module, "_UiPath")
    return module


def inspect_inputs(runs):
    hashes = {}
    for run in runs:
        methods = Counter()
        files = list(run.glob("run*.jsonl"))
        assert {file.stem for file in files} == {"run", *(f"run-gw{i}" for i in range(4))}
        for file in [run / "manifest.json", *files]:
            data = file.read_bytes()
            hashes[file] = sha256(data).digest()
            if file.suffix == ".jsonl":
                for line in data.splitlines():
                    if b'"step.start"' in line:
                        event = json.loads(line)
                        if event["kind"] == "step.start":
                            methods[(event.get("operation") or {}).get("method")] += 1
        print(run.name, sum(file.stat().st_size for file in files), "bytes", methods)
    return hashes


def execute(module, left, right, expected_reads):
    raw_open, snapshot = Path.open, module._snapshot
    reads = Counter()
    snapshots = []
    output = io.StringIO()

    def count_open(path, *args, **kwargs):
        if path.suffix == ".jsonl":
            reads[path] += 1
        return raw_open(path, *args, **kwargs)

    def time_snapshot(events):
        start = perf_counter_ns()
        result = snapshot(events)
        snapshots.append(perf_counter_ns() - start)
        return result

    args = ["inspect", str(right), "--compare-all", str(left), "--json"]
    with (
        patch.object(variant_comparison, "comparison", module),
        patch.object(module, "_snapshot", time_snapshot),
        patch.object(Path, "open", count_open),
        redirect_stdout(output),
    ):
        gc.collect()
        cpu, wall = process_time_ns(), perf_counter_ns()
        rc = cli(args)
        wall, cpu = perf_counter_ns() - wall, process_time_ns() - cpu
    assert rc == 0 and len(snapshots) == 2
    assert reads == expected_reads, (reads, expected_reads)
    raw = output.getvalue()
    report = json.loads(raw)
    assert not report["changed"] and report["diagnostic_only"]
    assert report["variants"]["retained"] == 1000
    assert report["variants"]["current_outcomes"] == dict(passed=996, failed=4)
    for side in ("baseline", "current"):
        counts = report["assertions"][side]
        assert counts["required"] == counts["observed"] == 1000
    return raw, (wall, cpu, sum(snapshots))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("series", type=Path)
    parser.add_argument("prior_module", type=Path)
    args = parser.parse_args()
    (left,) = (args.series.resolve() / "0-full" / "runs").iterdir()
    (right,) = (args.series.resolve() / "0-shell" / "runs").iterdir()
    versions = load_baseline(args.prior_module), comparison
    inputs = inspect_inputs((left, right))
    ledgers = Counter(f for f in inputs if f.suffix == ".jsonl")
    samples = ([], [])
    reference = None
    for i in range(-1, 6):
        for side in (i % 2, 1 - i % 2):
            raw, sample = execute(versions[side], left, right, ledgers)
            if reference is None:
                reference = raw
            assert raw == reference
            if i >= 0:
                samples[side].append(sample)
        print("warmup" if i < 0 else f"pair {i + 1}", "ok", flush=True)
    assert all(sha256(file.read_bytes()).digest() == digest for file, digest in inputs.items())
    print("JSON identical, one open per ledger, input hashes unchanged")
    for pos, metric in enumerate(("wall", "cpu", "snapshot wall")):
        old, new = [[row[pos] / 1e6 for row in group] for group in samples]
        print(metric, "ms", [[round(n, 2) for n in group] for group in (old, new)])
        print(
            "medians ms",
            round(median(old), 2),
            round(median(new), 2),
            "paired median delta ms",
            round(median(b - a for a, b in zip(old, new)), 2),
            "total delta %",
            round(100 * (sum(new) / sum(old) - 1), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
