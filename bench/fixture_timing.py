"""Short local pytest cases for measuring opt-in fixture timing overhead.

Run with python -m bench.fixture_timing NEW_DIRECTORY. No browser or user data.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

from testence._process import run_owned
from testence.evidence import RUN_ID_ENV
from testence.timing import load

SOURCE = """import pytest

@pytest.fixture(scope="module")
def shared():
    yield 11

@pytest.fixture
def local(shared,request):
    request.addfinalizer(lambda:None)
    yield shared+1

@pytest.mark.parametrize("i",range({cases}))
def test_item(i,local):
    assert i>=0 and local==12
"""


def replay(root: Path, enabled: bool, cases: int, label: str) -> dict:
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop(RUN_ID_ENV, None)
    env.pop("PYTEST_XDIST_WORKER", None)
    env.pop("PYTEST_ADDOPTS", None)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    target = root / label
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-p",
        "testence.pytest_plugin",
        "--testence-headless",
        "--rootdir",
        str(root),
        "--basetemp",
        str(target / "tmp"),
        "--testence-runs-root",
        str(target / "runs"),
        "-q",
    ]
    if enabled:
        command.append("--testence-fixture-timing")
    started = time.perf_counter()
    result = run_owned(command, cwd=root, env=env, timeout=300, output_limit=6000)
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    if result.returncode or result.timed_out:
        raise RuntimeError(result.stdout + result.stderr)
    (directory,) = (target / "runs").iterdir()
    report = load(directory)
    expected = {f"test_costs.py::test_item[{i}]" for i in range(cases)}
    if (
        report["tests"] != cases
        or {r["test"] for r in report["by_test"] if r["status"] == "passed"} != expected
    ):
        raise ValueError("Different cases or incomplete results")
    if report["attempt_timing"]["completed"] != cases:
        raise ValueError("Unexpected attempt count")
    summary = report["fixture_timing"]
    if enabled:
        fixtures = {r["name"]: r for r in summary["by_fixture"]}
        for name, n in (("local", cases), ("shared", 1)):
            row = fixtures[name]
            if (row["setups"], row["teardowns"], row["callbacks"]) != (
                n,
                n,
                n * (2 if name == "local" else 1),
            ):
                raise ValueError("Wrong fixture counts")
    elif summary is not None:
        raise ValueError("Unexpected instrumentation")
    return {
        "label": label,
        "enabled": enabled,
        "process_ms": elapsed,
        "wall_ms": report["wall_ms"],
        "phases": report["phases_ms"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--cases", type=int, default=1000)
    parser.add_argument("--pairs", type=int, default=4)
    args = parser.parse_args()
    if args.cases < 1 or args.pairs < 1:
        parser.error("positive cases and pairs required")
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    (root / "test_costs.py").write_text(SOURCE.format(cases=args.cases), encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (root / "testence.json").write_text(
        '{"project_id":"costs","base_url":"http://127.0.0.1:1"}', encoding="utf-8"
    )
    deltas = []
    for i in range(args.pairs):
        records = {}
        for enabled in [False, True] if i % 2 == 0 else [True, False]:
            record = replay(root, enabled, args.cases, f"{i}-{'on' if enabled else 'off'}")
            records[enabled] = record
            print(json.dumps(record), flush=True)
        deltas.append(records[True]["wall_ms"] - records[False]["wall_ms"])
    print(
        json.dumps(
            {
                "pairs": args.pairs,
                "cases": args.cases,
                "median_extra_ms": statistics.median(deltas),
                "paired_ms": deltas,
            }
        )
    )


if __name__ == "__main__":
    main()
