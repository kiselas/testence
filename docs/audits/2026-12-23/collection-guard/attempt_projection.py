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


def validate_banquets(run):
    assert len(run.tests) == 24 and not run.integrity_errors
    assert Counter((t.status, t.assurance) for t in run.tests) == {
        ("passed", "verified"): 20,
        ("failed", "violated"): 4,
    }


def compare(left, right, path):
    """Compare outside timed regions, including JSON numbers vs flags."""
    assert type(left) is type(right), (path, type(left).__name__, type(right).__name__)
    if isinstance(left, dict):
        assert left.keys() == right.keys(), path
        for key, value in left.items():
            compare(value, right[key], f"{path}.{key}")
    elif isinstance(left, (list, tuple)):
        assert len(left) == len(right), path
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            compare(a, b, f"{path}[{i}]")
    else:
        assert left == right, path


def measure(label, functions, rounds, check=validate):
    times = [[], []]
    for i in range(rounds):
        for index in (0, 1) if i % 2 == 0 else (1, 0):
            gc.collect()
            start = perf_counter_ns()
            result = functions[index]()
            duration = (perf_counter_ns() - start) / 1e6
            check(result)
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
    parser.add_argument("--banquets", type=Path, help="Local NextDish 24-case run directory")
    parser.add_argument(
        "--base",
        choices=(BASE, "5b0ff28", "bf2ac07", "52e124c", "a1e435e", "9b933bb", "665df0a"),
        default=BASE,
    )
    args = parser.parse_args()
    print("baseline", args.base, flush=True)
    base = prior("export/_model", args.base)
    reconcile = prior("evidence/reconcile", args.base)
    # Otherwise the historical projection also uses today's assurance logic.
    reconcile.evaluate_attempt = prior("assurance", args.base).evaluate_attempt
    base.reconcile_events = reconcile.reconcile_events
    # from_directory imports the installed reader, including for a historic
    # model. Compare both reader versions explicitly for the post-S8-365 runs.
    baseline_reader = prior("evidence/reader", args.base) if args.base != BASE else None
    runs = [(args.banquets, validate_banquets)] if args.banquets else []
    for channel in ("0-full", "0-shell"):
        (root,) = (args.series / channel / "runs").iterdir()
        runs.append((root, validate))
    for root, check in runs:
        rows = read_raw_run(root)
        old_rows = baseline_reader.read_run_ledgers(root) if baseline_reader else read_raw_run(root)
        compare(old_rows, rows, "ledger")
        print(root.name, len(rows), flush=True)
        a = base.LoadedRun.from_events(old_rows, root)
        b = LoadedRun.from_events(rows, root)
        check(a)
        check(b)
        compare(asdict(a), asdict(b), "model")
        print("all fields match", flush=True)
        del a, b, old_rows

        def project(reader, raw=rows, directory=root):
            return lambda: reader.from_events(raw, directory)

        def read(reader, directory=root):
            return lambda: reader.from_directory(directory)

        measure("projection", [project(cls) for cls in (base.LoadedRun, LoadedRun)], 8, check)
        measure("from_directory", [read(cls) for cls in (base.LoadedRun, LoadedRun)], 6, check)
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
                check,
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
