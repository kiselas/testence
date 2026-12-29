"""Cross over form sizes, then repeat with the original driver and no extra JS."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from orders77 import HERE

from phases import base, cell  # isort: skip

ARMS = ("small", "large")


def run(folder, mode, pairs):
    folder.mkdir()
    ref = cell(folder.parent / "controls", "node")[0]
    assert ref == cell(folder.parent / "controls", "browser")[0]
    results = {}
    for i in range(pairs):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            name = f"p{i}-{arm}"
            with (folder / f"{name}.log").open("x") as log:
                start = time.perf_counter_ns()
                subprocess.run(
                    [sys.executable, "-B", str(HERE / "orders77.py"), str(folder), name, arm, mode],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                elapsed = (time.perf_counter_ns() - start) / 1e6
            stamp, clock, steps = cell(folder, name)
            assert stamp == ref and len(steps) == 32
            assert base.read(folder / name / "ci.json")["quality"]["mode"] == "assurance"
            results[name] = dict(
                process=elapsed, pytest=clock["pytest_ms"], through=clock["through_ci_ms"]
            )
            print(name, round(elapsed, 2), clock["through_ci_ms"], flush=True)
            (folder / "times.json").write_text(json.dumps(dict(results=results, identity=stamp)))


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    mode = sys.argv[2]
    assert mode in ("stock", "probe")
    run(Path(sys.argv[1]).resolve(), mode, int(sys.argv[3]))
