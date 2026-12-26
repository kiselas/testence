"""Compare the complete attempt projection with a pinned baseline on S8-306 ledgers."""

import argparse
import gc
import subprocess
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from types import ModuleType

from testence.evidence.reader import read_run_ledgers
from testence.export import LoadedRun
from testence.metrics import read_raw_run

BASE = "da9b5d5"


def prior(path, revision=BASE):
    source = subprocess.check_output(["git", "show", f"{revision}:src/testence/{path}.py"])
    module = ModuleType("testence." + path.replace("/", ".") + "_prior")
    module.__package__ = module.__name__.rpartition(".")[0]
    sys.modules[module.__name__] = module
    exec(compile(source, path, "exec"), module.__dict__)
    return module


def validate(run):
    assert len(run.tests) == 1000 and not run.integrity_errors
    assert Counter(t.status for t in run.tests) == {"passed": 996, "failed": 4}
    assert len({t.variant_id for t in run.tests}) == 1000


def measure(label, functions, rounds):
    times = [[], []]
    for i in range(rounds):
        for index in (0, 1) if i % 2 == 0 else (1, 0):
            gc.collect()
            start = perf_counter_ns()
            result = functions[index]()
            duration = (perf_counter_ns() - start) / 1e6
            validate(result)
            times[index].append(duration)
            del result
    before, after = map(median, times)
    wins = sum(a > b for a, b in zip(*times, strict=True))
    print(
        label,
        "median_ms",
        round(before, 3),
        round(after, 3),
        "saving_pct",
        round(100 * (before - after) / before, 2),
        "wins",
        wins,
        "/",
        rounds,
    )
    print("samples_ms", [[round(t, 3) for t in pair] for pair in zip(*times, strict=True)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path)
    parser.add_argument(
        "--base", choices=(BASE, "5b0ff28", "bf2ac07", "52e124c", "a1e435e"), default=BASE
    )
    args = parser.parse_args()
    print("baseline", args.base, flush=True)
    base = prior("export/_model", args.base)
    base.reconcile_events = prior("evidence/reconcile", args.base).reconcile_events
    # from_directory imports the installed reader, including for a historic
    # model. Compare both reader versions explicitly for the post-S8-365 runs.
    baseline_reader = prior("evidence/reader", args.base) if args.base != BASE else None
    for channel in ("0-full", "0-shell"):
        (root,) = (args.series / channel / "runs").iterdir()
        rows = read_raw_run(root)
        if baseline_reader:
            assert baseline_reader.read_run_ledgers(root) == rows
        print(root.name, len(rows), flush=True)
        a = base.LoadedRun.from_events(rows, root)
        b = LoadedRun.from_events(rows, root)
        validate(a)
        validate(b)
        assert a.events == b.events
        assert asdict(a) == asdict(b)
        print("all fields match", flush=True)
        del a, b

        def project(reader, raw=rows, directory=root):
            return lambda: reader.from_events(raw, directory)

        def read(reader, directory=root):
            return lambda: reader.from_directory(directory)

        measure("projection", [project(cls) for cls in (base.LoadedRun, LoadedRun)], 8)
        measure("from_directory", [read(cls) for cls in (base.LoadedRun, LoadedRun)], 6)
        if baseline_reader:

            def combined(model, load, directory=root):
                return lambda: model.from_events(load(directory), directory)

            measure(
                "ledger_and_projection",
                [
                    combined(base.LoadedRun, baseline_reader.read_run_ledgers),
                    combined(LoadedRun, read_run_ledgers),
                ],
                8,
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
