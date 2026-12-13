"""Interleaved pytest processes, same 1,000 synthetic DSL steps, no browser or network."""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

CASE = """import time
import pytest
from testence.dsl import Actions

@pytest.mark.parametrize('trial', range(40))
def test_profile(trial,testence_writer,request):
    ex=Actions(object(),testence_writer,request.node.nodeid)
    with ex.step('outer'):
        for index in range(24):
            with ex.step('inner'):
                assert index >= 0
    if trial < 0:
        time.sleep(20)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=10)
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    (root / "test_case.py").write_text(CASE, encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    samples = []
    for i in range(args.pairs):
        row = {}
        for arm in ("before", "after") if i % 2 == 0 else ("after", "before"):
            source = (args.base if arm == "before" else Path("src")).resolve()
            ident = f"{arm}-{i + 1}"
            env = {
                **os.environ,
                "PYTHONPATH": str(source),
                "TESTENCE_RUN_ID": ident,
                "TESTENCE_RUNS_ROOT": str(root / "runs"),
                "TESTENCE_AUTH": "none",
            }
            code = "import testence,pytest,sys; from pathlib import Path; assert Path(testence.__file__).resolve().parents[1]==Path(sys.argv[1]);sys.exit(pytest.main(['-q','-p','no:cacheprovider','test_case.py']))"
            start = time.perf_counter()
            result = subprocess.run(
                [sys.executable, "-c", code, str(source)],
                cwd=root,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=90,
            )
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            (root / (ident + ".log")).write_bytes(result.stdout)
            if result.returncode or b"40 passed" not in result.stdout:
                raise RuntimeError(ident)
            if (b"testence profile (" in result.stdout) != (arm == "after"):
                raise AssertionError("unexpected terminal profiler output")
            data = (root / "runs" / ident / "run.jsonl").read_text(encoding="utf-8")
            steps = [
                e for line in data.splitlines() if (e := json.loads(line))["kind"] == "step.end"
            ]
            if len(steps) != 1000 or not all(e["status"] == "ok" for e in steps):
                raise AssertionError("expected 1000 green steps")
            row[arm] = elapsed
        row["delta_ms"] = round(row["after"] - row["before"], 2)
        samples.append(row)
        print(i + 1, row, flush=True)
    doc = {
        "schema": "testence/profiler-cost/1",
        "samples": samples,
        "median": {
            name: round(statistics.median(r[name] for r in samples), 2) for name in samples[0]
        },
        "paired_delta_pct": round(
            statistics.median(r["delta_ms"] / r["before"] * 100 for r in samples), 2
        ),
    }
    (root / "summary.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(doc["median"], doc["paired_delta_pct"])


if __name__ == "__main__":
    main()
