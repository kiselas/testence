"""Cross over all schedules; validate the ledger before timing the next process."""

import itertools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from orders76 import HERE
from sources import ARMS

from phases import base, cell  # isort: skip


def series(folder, mode, arms, repeat=1):
    folder.mkdir()
    results = {}
    ref = None
    for i, order in enumerate(list(itertools.permutations(arms)) * repeat):
        for arm in order:
            name = f"p{i}-{arm}"
            with (folder / (name + ".log")).open("x") as log:
                begin = time.perf_counter_ns()
                subprocess.run(
                    [sys.executable, "-B", str(HERE / "orders76.py"), str(folder), arm, name, mode],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                elapsed = (time.perf_counter_ns() - begin) / 1e6
            stamp, clock, steps = cell(folder, name)
            if ref is None:
                ref = stamp
            assert ref == stamp and len(steps) == 32
            path = folder / name / "runs" / f"session-{name}"
            values = {}
            for rows in base.attempts(path):
                ends = [e for e in rows if e["kind"] == "step.end"]
                assert [ends[i]["fingerprint"]["text"] for i in (1, 4)] == ["Pending", "Saved"]
                number = base.NUMBERS[rows[0]["parameters"]["number"]]
                values[number] = [r["duration_ms"] for r in ends]
            assert set(values) == set(range(32))
            results[name] = dict(
                process=elapsed,
                pytest=clock["pytest_ms"],
                through=clock["through_ci_ms"],
                steps=values,
            )
            print(name, round(elapsed, 2), clock["through_ci_ms"], flush=True)
            (folder / "times.json").write_text(json.dumps(dict(identity=ref, results=results)))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    mode = sys.argv[2]
    assert mode in ("stock", "probe")
    series(Path(sys.argv[1]).resolve(), mode, tuple(ARMS))
