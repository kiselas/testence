"""Rotate fresh pytest processes and verify every collected case and binding."""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

from live import PLAN, SETTINGS, SOURCE, expected, variant, write

from testence.evidence import RUN_ID_ENV
from tests.owned_pytest import run_pytest

HOOK = """
from pathlib import Path
from time import perf_counter_ns
import json
import pytest
import testence

times = {"src": str(Path(testence.__file__).resolve().parents[1])}

@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(items):
    start=perf_counter_ns()
    result=yield
    times["contracts"]=(perf_counter_ns()-start)/1e6
    return result

@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_finish(session):
    assert session.config.option.collectonly
    start=perf_counter_ns()
    result=yield
    times["finish"]=(perf_counter_ns()-start)/1e6
    Path("times.json").write_text(json.dumps(times))
    return result

def pytest_runtest_setup(item):
    raise AssertionError("This benchmark is collection only")
"""


def sample(path, src, guard, widths):
    path.mkdir()
    write(path / "testence.json", SETTINGS)
    write(path / "plan.json", PLAN)
    write(path / "expected.json", expected(widths))
    write(path / "widths.json", widths)
    (path / "test_form.py").write_text(SOURCE, encoding="utf-8")
    (path / "conftest.py").write_text(HOOK, encoding="utf-8")
    env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONPATH": str(src)}
    for key in (RUN_ID_ENV, "PYTEST_XDIST_WORKER", "SWAP_WIDTHS"):
        env.pop(key, None)
    flags = ["--testence-variant-inventory", "expected.json"] if guard else []
    t = perf_counter_ns()
    proc = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-q",
            "--rootdir",
            str(path),
            "--testence-headless",
            "--collect-only",
            *flags,
        ],
        env=env,
        cwd=path,
        timeout=90,
    )
    elapsed = (perf_counter_ns() - t) / 1e6
    if proc.returncode:
        (path / "error.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
        raise AssertionError(f"collection {path.name} exited {proc.returncode}")
    times = json.loads((path / "times.json").read_text())
    assert Path(times.pop("src")) == src.resolve()
    times["process"] = elapsed
    (ledger,) = (path / "runs").glob("*/run.jsonl")
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["kind"] == "run.end" and rows[-1]["exit_code"] == 0
    (collection,) = [e for e in rows if e["kind"] == "collection.end"]
    assert collection["selected"] == len(widths) == len(collection["cases"])
    assert collection["nodeids"] == [c["nodeid"] for c in collection["cases"]]
    for width, case in zip(widths, collection["cases"], strict=True):
        assert case["variant_id"] == variant(width)
        assert case["claims"] == ["visible"]
        assert [a["id"] for a in case["assertions"] if a["required"]] == ["a.visible"]
    return times, collection["cases"], ledger.parent.name


def measure(root, old, baseline, current, n, reverse):
    arms = {
        "base": (old, False),
        "cached": (current, False),
        "guard": (baseline, True),
        "both": (current, True),
    }
    root.mkdir()
    values = {k: [] for k in arms}
    names = list(arms)
    reference = None
    with (root / "summary.jsonl").open("x", encoding="utf-8") as log:
        for i in range(-1, n):
            order = names[i % 4 :] + names[: i % 4]
            if (i >= 4) != reverse:
                order.reverse()
            for name in order:
                row, cases, run_id = sample(
                    root / f"{i}-{name}", *arms[name], list(range(300, 1300))
                )
                if reference is None:
                    reference = cases
                assert reference == cases, (i, name)
                log.write(json.dumps(dict(pair=i, arm=name, times=row, run=run_id)) + "\n")
                log.flush()
                if i >= 0:
                    values[name].append(row)
            print("round", i, run_id, flush=True)
    for left, right in (
        ("base", "cached"),
        ("guard", "both"),
        ("base", "both"),
        ("cached", "both"),
    ):
        for field in ("process", "contracts", "finish"):
            a, b = ([row[field] for row in values[name]] for name in (left, right))
            print(
                left,
                right,
                field,
                *(
                    round(x, 3)
                    for x in (
                        statistics.median(a),
                        statistics.median(b),
                        100 * (1 - sum(b) / sum(a)),
                    )
                ),
                sum(x > y for x, y in zip(a, b, strict=True)),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("old", type=Path)
    parser.add_argument("guard", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    measure(args.out, args.old, args.guard, args.current, args.rounds, args.reverse)
