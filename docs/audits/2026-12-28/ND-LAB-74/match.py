"""Differential checks and timings against the unmodified matcher in git."""

import importlib.util
import json
import random
import sys
import time
from pathlib import Path
from statistics import median

import testence.testplan as new


def previous(root):
    path = root / "1317dbc/src/testence/testplan.py"
    spec = importlib.util.spec_from_file_location("baseline_testplan", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def candidates(n):
    return [
        new.SelectionCandidate(
            f"tests\\t.py::test_order[{i}]",
            "shop",
            f"save-{i // 4}",
            str(i),
            str(i // 3) if i % 7 else None,
            f"t#order_{i // 5}",
        )
        for i in range(n)
    ]


def result(module, plan, items, policy):
    try:
        actual = module.resolve(plan, items, unresolved=policy)
    except module.TestPlanError as error:
        return str(error)
    return actual.selected, actual.unresolved


def compare(old):
    rng = random.Random(486)
    items = candidates(32)
    items.extend(
        [
            new.SelectionCandidate("1", "shop", "save", "default", "t#order_0", ""),
            new.SelectionCandidate("", "p", "c", "v"),
        ]
    )
    ids = [None, "absent", "t#order_0", "1", *[c.allure_id for c in items]]
    selectors = [
        None,
        "",
        "missing",
        "1",
        *[
            s
            for c in items
            for s in (c.nodeid.replace("\\", "/"), c.full_name, c.namespaced_selector)
        ],
    ]
    for i in range(1600):
        rng.shuffle(items)
        subset = items[: rng.randrange(len(items) + 1)]
        entries = [
            new.TestPlanEntry(rng.choice(ids), rng.choice(selectors))
            for _ in range(rng.randrange(24))
        ]
        if entries and i % 2:
            entries.append(entries[0])
        plan = new.TestPlan("1.0", tuple(entries))
        for mode in ("warn", "fail"):
            a, b = [result(m, plan, subset, mode) for m in (old, new)]
            assert a == b, (i, mode, a, b)
    print("equivalent", 3200, flush=True)


def timings(old):
    data = {}
    for n, rounds, batch in [(1, 30, 2000), (32, 30, 32), (256, 16, 1), (1024, 10, 1)]:
        items = candidates(n)
        for label, entries in (
            ("single", [new.TestPlanEntry(selector=items[-1].nodeid.replace("\\", "/"))]),
            ("ids", [new.TestPlanEntry(id=str(i)) for i in range((n + 2) // 3)]),
            ("nodes", [new.TestPlanEntry(selector=c.nodeid.replace("\\", "/")) for c in items]),
            ("mixed", [new.TestPlanEntry(c.allure_id, c.namespaced_selector) for c in items]),
        ):
            if label == "ids" and n == 1:
                continue
            plan = new.TestPlan("1.0", tuple(entries))
            reference = old.resolve(plan, items)
            samples = [[], []]
            for i in range(-2, rounds):
                for arm in (i % 2, 1 - i % 2):
                    resolve = (old, new)[arm].resolve
                    start = time.perf_counter_ns()
                    for _ in range(batch):
                        actual = resolve(plan, items)
                    ns = (time.perf_counter_ns() - start) / batch
                    assert (
                        actual.selected == reference.selected
                        and actual.unresolved == reference.unresolved
                    )
                    if i >= 0:
                        samples[arm].append(ns / 1000)
            data[f"{n}-{label}"] = samples
            print(n, label, *(round(median(v), 3) for v in samples), flush=True)
    return data


if __name__ == "__main__":
    assert __debug__ and Path(new.__file__).resolve().parents[2] == Path.cwd()
    folder = Path(sys.argv[1])
    baseline = previous(folder)
    compare(baseline)
    (folder / f"{sys.argv[2]}.json").write_text(json.dumps(timings(baseline)))
