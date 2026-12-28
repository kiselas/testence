"""Paired reader timings on identical ledgers after each fresh interpreter import."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median


def measure(root, side):
    import testence
    from testence.contracts import load_plan
    from testence.export import LoadedRun
    from testence.metrics import read_raw_run
    from testence.ui_policy import ui_plan_errors

    assert Path(testence.__file__).resolve().parent.parent == root / side / "src"
    samples = []
    for arm in ("base", "new"):
        path = root / f"p0-{arm}"
        source = path / "runs" / f"fresh-p0-{arm}"
        events = read_raw_run(source)
        plan = load_plan(path / "plan.json")
        expected = json.loads((path / "result.json").read_bytes())["results"]
        samples.append((events, source, plan, expected))

    def replay():
        data = []
        for events, source, plan, expected in samples:
            run = LoadedRun.from_events(events, source)
            assert not run.integrity_errors
            assert {t.nodeid.split("[")[-1][:-1]: t.assurance for t in run.tests} == expected
            errors = ui_plan_errors(run, plan)
            assert any(
                "[client-repair]" in e and "between click and fresh read" in e for e in errors
            )
            data.append(
                (
                    [(t.nodeid, t.status, t.assurance, t.assurance_reasons) for t in run.tests],
                    errors,
                )
            )
        return data

    baseline = replay()
    durations = []
    for _ in range(25):
        start = time.perf_counter_ns()
        actual = replay()
        durations.append((time.perf_counter_ns() - start) / 2e6)
        assert actual == baseline
    print(
        json.dumps(
            dict(
                samples=durations,
                signature=hashlib.sha256(json.dumps(baseline).encode()).hexdigest(),
            )
        )
    )


def pairs(root):
    data = []
    signature = None
    for i in range(6):
        row = {}
        for arm in ("base", "new")[:: 1 if i % 2 == 0 else -1]:
            output = subprocess.check_output(
                [sys.executable, "-B", __file__, str(root), arm],
                env=dict(os.environ, PYTHONPATH=str(root / arm / "src")),
                timeout=90,
            )
            report = json.loads(output)
            if signature is None:
                signature = report["signature"]
            assert report["signature"] == signature
            row[arm] = report["samples"]
        data.append(row)
        print(i, median(row["base"]), median(row["new"]), flush=True)
    (root / "reader.json").write_text(json.dumps(dict(signature=signature, pairs=data)))
    delta = [median(row["new"]) - median(row["base"]) for row in data]
    print(signature, "paired ms per 22", round(median(delta), 4), "wins", sum(d < 0 for d in delta))


if __name__ == "__main__":
    assert __debug__
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        pairs(folder)
    else:
        measure(folder, sys.argv[2])
