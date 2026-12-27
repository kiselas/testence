"""Alternate capture order across fresh processes on the same host."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def run(root, modes, pairs, *, driver=Path(__file__).with_name("driver.py")):
    root.mkdir()
    target = None
    samples = {m: [] for m in modes}
    for i in range(pairs):
        for mode in modes[:: (-1 if i % 2 else 1)]:
            path = root / f"p{i}-{mode}"
            with path.with_suffix(".log").open("x") as logfile:
                begin = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(driver),
                        str(path),
                        mode,
                    ],
                    stdout=logfile,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                elapsed = time.perf_counter() - begin
            data = json.loads((path / "result.json").read_text())
            workload = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256", "counts")]
            if target is None:
                target = workload
            assert workload == target
            assert data["verified"] == data["variants"] == 12 and data["pytest"] == data["ci"] == 0
            assert len(data["timing"]["workers"]) == 4
            samples[mode].append(elapsed)
            print(i, mode, round(elapsed, 4), data["clock"]["through_ci_ms"], flush=True)
            (root / "times.json").write_text(json.dumps(samples))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve(), sys.argv[2:4], int(sys.argv[4]))
