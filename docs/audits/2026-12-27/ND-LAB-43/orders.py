"""Run the unchanged session_scale fixture on both snapshots, four workers throughout."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = "782f23b"
NEW = "6721275"
CASES = 12


def series(snapshots, root):
    root.mkdir()
    times = {BASE: [], NEW: []}
    reference = None
    for i in range(8):
        for version in list(times)[:: (-1 if i % 2 else 1)]:
            source = snapshots / version
            test = source / "bench/session_scale.py"
            assert test.read_bytes() == subprocess.check_output(
                ["git", "show", f"{version}:bench/session_scale.py"]
            )
            output = root / f"p{i}-{version}"
            with output.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", str(test), "--out", str(output), "--cases", str(CASES)],
                    env=dict(os.environ, PYTHONPATH=str(source / "src")),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                )
                elapsed = time.perf_counter() - start
            data = json.loads((output / "result.json").read_text())
            assert data["verified"] == data["variants"] == CASES
            assert data["pytest"] == data["ci"] == 0 and len(data["timing"]["workers"]) == 4
            workload = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")]
            if reference is None:
                reference = workload
            assert workload == reference
            times[version].append(elapsed)
            print(i, version, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(times))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    series(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
