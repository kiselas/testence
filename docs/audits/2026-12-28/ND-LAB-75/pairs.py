"""Interleave 32-order blocks. Verify every attempt and all evidence before comparison."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

from run import HERE

import results71  # isort: skip

base, cell = results71.base, results71.cell

ARMS = ("base", "candidate")


def run(folder, mode, pairs):
    folder.mkdir()
    times = {}
    identity = None
    samples = {}
    for i in range(pairs):
        for arm in ARMS[:: (-1 if i % 2 else 1)]:
            name = f"p{i}-{arm}"
            source = str(folder.parent / arm)
            with (folder / (name + ".log")).open("x") as log:
                begin = time.perf_counter_ns()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(HERE / "run.py"),
                        str(folder),
                        source,
                        name,
                        "32",
                        mode,
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                ms = (time.perf_counter_ns() - begin) / 1e6
            stamp, clock, steps = cell(folder, name)
            if identity is None:
                identity = stamp
            assert identity == stamp
            assert len(steps) == 32
            path = folder / name / "runs" / f"session-{name}"
            values = {}
            for events in base.attempts(path):
                for event in events:
                    if event["kind"] == "step.end":
                        step = event["step"]
                        if step in ("s2", "s5"):
                            expected = "Pending" if step == "s2" else "Saved"
                            assert event["fingerprint"]["text"] == expected
                        values.setdefault(step, []).append(event["duration_ms"])
            assert all(len(v) == 32 for v in values.values()) and len(values) == 6
            samples[name] = values
            row = {k: median(v) for k, v in values.items()}
            row.update(pytest=clock["pytest_ms"], through=clock["through_ci_ms"], process=ms)
            times[name] = row
            print(name, round(ms), row["s2"], flush=True)
            (folder / "times.json").write_text(
                json.dumps(dict(identity=identity, times=times, samples=samples))
            )
    for k in row:
        deltas = [times[f"p{i}-candidate"][k] - times[f"p{i}-base"][k] for i in range(pairs)]
        print(k, round(median(deltas), 3), [round(v, 2) for v in deltas])


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    output = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    assert mode in ("stock", "probe", "repeat", "large")
    run(output, mode, int(sys.argv[3]))
