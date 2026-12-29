"""Run from NextDish tests_e2e/testence with a fresh local receipt directory."""

import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter


def measure(directory: Path) -> int:
    directory.mkdir(parents=True, exist_ok=False)
    reference = None
    status = 0
    for number, separate in enumerate((True, False, False, True), 1):
        command = [sys.executable, "-m", "stand.probe_editor"]
        if separate:
            command.append("--separate")
        started = perf_counter()
        run = subprocess.run(command, capture_output=True, timeout=180, check=False)
        elapsed = perf_counter() - started
        (directory / f"editor-{number}.json").write_bytes(run.stdout)
        (directory / f"editor-{number}.log").write_bytes(run.stderr)
        report = json.loads(run.stdout)
        results = report["results"]
        print(
            number,
            report["builds"],
            report["seconds"],
            round(elapsed, 3),
            report["trials"],
            report["failed"],
            report["errors"],
            run.returncode,
            flush=True,
        )
        if report["synthetic"] is not True or report["builds"] != (4 if separate else 1):
            raise ValueError("Unexpected editor mode")
        if report["trials"] != 22 or len(results) != 22 or len({r["name"] for r in results}) != 22:
            raise ValueError("Variant coverage changed")
        if report["errors"] or run.returncode != int(bool(report["failed"])):
            raise ValueError("Unexpected error or exit status")
        samples = [
            line
            for line in run.stderr.splitlines()
            if b"text=True" in line and b"sampled=False" in line
        ]
        if len(samples) != 16:
            raise ValueError("Missing visibility controls")
        if reference is None:
            reference = (results, samples)
        elif reference != (results, samples):
            raise ValueError("Variant outcomes changed")
        status |= run.returncode
    return status


if __name__ == "__main__":
    raise SystemExit(measure(Path(sys.argv[1])))
