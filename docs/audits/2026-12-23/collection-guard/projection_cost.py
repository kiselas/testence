"""Compare report construction on the same already-read sanitized events."""

import argparse
import gc
import importlib.util
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.evidence.reader import read_run_ledgers
from testence.export import LoadedRun


def module(path):
    name = "baseline_" + path.stem
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def compare(path, before, pairs):
    raw = read_run_ledgers(path)
    old = before.from_events(raw)
    new = LoadedRun.from_events(raw)
    assert old.run_status == new.run_status == "passed"
    assert not old.integrity_errors and not new.integrity_errors
    assert old.events == new.events
    assert old.tests and len(old.tests) == len(new.tests)
    assert all(
        vars_of_test(a) == vars_of_test(b) for a, b in zip(old.tests, new.tests, strict=True)
    )
    count = len(old.tests)
    del old, new
    timings = [[], []]
    for i in range(pairs):
        for slot in (i % 2, 1 - i % 2):
            factory = (before, LoadedRun)[slot]
            gc.collect()
            start = perf_counter_ns()
            run = factory.from_events(raw)
            timings[slot].append((perf_counter_ns() - start) / 1e6)
            assert len(run.tests) == count
            del run
    a, b = map(median, timings)
    differences = [y - x for x, y in zip(*timings, strict=True)]
    print(
        path.name,
        count,
        len(raw),
        "before",
        round(a, 3),
        "after",
        round(b, 3),
        "paired delta ms",
        round(median(differences), 3),
        "faster",
        sum(x < 0 for x in differences),
        "/",
        pairs,
        flush=True,
    )


def vars_of_test(test):
    return (
        test.project_id,
        test.case_id,
        test.variant_id,
        test.nodeid,
        test.attempt_id,
        test.proof_id,
        test.status,
        test.assurance,
        test.flaky,
        [vars_of_test(r) for r in test.reruns],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--pairs", type=int, default=10)
    args = parser.parse_args()
    model = module(args.baseline / "export/_model.py")
    model.reconcile_events = module(args.baseline / "evidence/reconcile.py").reconcile_events
    for root in args.runs:
        compare(root, model.LoadedRun, args.pairs)
