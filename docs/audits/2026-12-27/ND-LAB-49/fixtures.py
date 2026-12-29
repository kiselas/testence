"""Time the existing keep-alive module end to end on two local source snapshots."""

import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from cycle import BASE, NEW

CHECK = """import os,sys
from pathlib import Path
import pytest
import testence.loopback
assert Path(testence.loopback.__file__).resolve().parents[1]==Path(os.environ["PYTHONPATH"])
raise SystemExit(pytest.main(sys.argv[1:]))
"""


def test_times(root):
    out = root / "fixtures"
    out.mkdir()
    times = {BASE: [], NEW: []}
    for i in range(4):
        for version in list(times)[:: (-1 if i % 2 else 1)]:
            label = f"p{i}-{version}"
            env = dict(
                os.environ,
                PYTHONPATH=str(root / version / "src"),
                TESTENCE_RUNS_ROOT=str(out / "runs"),
            )
            begin = time.perf_counter()
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    CHECK,
                    "-q",
                    "tests/test_api_keepalive.py",
                    "--durations=12",
                    "-p",
                    "no:cacheprovider",
                    f"--basetemp={out / label}",
                ],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=120,
            )
            elapsed = time.perf_counter() - begin
            (out / f"{label}.log").write_bytes(result.stdout)
            assert result.returncode == 0 and b"10 passed" in result.stdout
            times[version].append(elapsed)
            print(label, elapsed, flush=True)
            (out / "times.json").write_text(json.dumps(times))
    for k, v in times.items():
        print(k, "median", statistics.median(v), "sum", sum(v))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    test_times(Path(sys.argv[1]).resolve())
