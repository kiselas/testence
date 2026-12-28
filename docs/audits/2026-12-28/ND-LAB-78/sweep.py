"""Cross over the archived versions without overlapping browser processes."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from orders78 import HERE

from phases import base, cell  # isort: skip
from verify77 import check_plans  # isort: skip

ARMS = ("base", "candidate")
PAIRS = {"probe": 2, "stock": 4}
HASHES = [
    "a63d71b2008f1bcf095b00b084452c475fec404bc20f605e2ba4fff971059089",
    "cde3e28204bcb96b75b034bcc5a9657eec22233ed6c6d96a9814c44bb426eb7e",
    "6bcee947e72c0d63ea4bdda8057ca2dde8d8226e6e0cbdf2b830faac339a5c54",
]


def run(root, mode, size):
    folder = root / f"{mode}-{size}"
    folder.mkdir()
    ref = cell(root / "pilot", "p0-candidate")[0]
    assert ref[:3] == HASHES
    times = {}
    for i in range(PAIRS[mode]):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            name = f"p{i}-{arm}"
            with (folder / f"{name}.log").open("x") as log:
                start = time.perf_counter_ns()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(HERE / "orders78.py"),
                        str(folder),
                        name,
                        arm,
                        size,
                        mode,
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                elapsed = (time.perf_counter_ns() - start) / 1e6
            stamp, clock, steps = cell(folder, name)
            assert stamp == ref and len(steps) == 32
            assert base.read(folder / name / "ci.json")["quality"]["mode"] == "assurance"
            times[name] = dict(
                process=elapsed, pytest=clock["pytest_ms"], through=clock["through_ci_ms"]
            )
            print(folder.name, name, round(elapsed, 2), clock["through_ci_ms"], flush=True)
            (folder / "times.json").write_text(json.dumps(times))
        check_plans(folder, i, ARMS)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    run(Path(sys.argv[1]).resolve(), *sys.argv[2:])
