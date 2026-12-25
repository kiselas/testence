"""Check the combined CLI on two thousand-case Chromium runs and a torn worker copy."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from combined_cli import ASSERTIONS, BOTH, VARIANTS, measure

from testence.variant_comparison import compare_all


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("series", type=Path)
    parser.add_argument("fault", type=Path)
    args = parser.parse_args()
    (left,) = (args.series / "0-full" / "runs").iterdir()
    (right,) = (args.series / "0-shell" / "runs").iterdir()
    report = compare_all(left, right)
    assert report["variants"]["retained"] == 1000
    assert report["variants"]["current_outcomes"] == dict(passed=996, failed=4)
    assert not report["changed"]
    for path in (left, right):
        ledgers = list(path.glob("run*.jsonl"))
        assert len(ledgers) == 5
        print(path.name, sum(f.stat().st_size for f in ledgers), "bytes", flush=True)
    measure("4 workers xdist load", left, right, 0, 1000, 4)
    args.fault.mkdir()
    for f in [right / "manifest.json", *right.glob("run*.jsonl")]:
        shutil.copyfile(f, args.fault / f.name)
    reference = compare_all(left, args.fault)
    assert reference == report
    with (args.fault / "run-gw2.jsonl").open("ab") as stream:
        stream.write(b'{"private-synthetic')
    for mode in (VARIANTS, ASSERTIONS, BOTH):
        p = subprocess.run(
            [sys.executable, "-m", "testence.cli", "inspect", args.fault, mode, left, "--json"],
            timeout=90,
            capture_output=True,
            check=False,
        )
        assert p.returncode == 2 and not p.stdout
        assert b"current" in p.stderr and b"private" not in p.stderr
        print("refused", mode, flush=True)
    assert compare_all(left, right) == report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
