"""Run old and new NextDish diagnostics in fresh Python processes on the same suite."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

# Every child starts before loading the stand, including the trace pair.
BOOT = """
import importlib.util, pathlib, runpy, sys
source, trace, module, *args = sys.argv[1:]
if trace == "1":
    import tracemalloc
    tracemalloc.start()
if not pathlib.Path(importlib.util.find_spec(module).origin).resolve().is_relative_to(pathlib.Path(source).resolve()):
    raise RuntimeError("stand imported from wrong tree")
sys.argv = [module, *args]
try:
    runpy.run_module(module, run_name="__main__")
finally:
    if trace == "1":
        print("peak", tracemalloc.get_traced_memory()[1], file=sys.stderr)
"""


def command(source: Path, live: Path, mode: str, trace: bool) -> tuple[dict, float, int]:
    runs = live / "runs"
    full = str(runs / "nd058-476")
    module, *args = {
        "ui": ["stand.review_ui", full],
        "login": ["stand.login_timing", "--serial", full],
        "both": ["stand.review_ui", full, "--with-logins"],
        "cycle": [
            "stand.review_cycle",
            *(str(runs / f"nd058-{n}") for n in (472, 473, 474)),
            str(live / "specs/banquet-back.md"),
            "stale-print-venue",
            "banquets.ru.core-463.paper.selection",
        ],
    }[mode]
    env = dict(os.environ, TESTENCE_KERNELS="reference", PYTHONUTF8="1")
    env["PYTHONPATH"] = os.pathsep.join((str(source), env.get("PYTHONPATH", "")))
    start = perf_counter_ns()
    proc = subprocess.run(
        [sys.executable, "-P", "-c", BOOT, str(source), str(int(trace)), module, *args],
        cwd=live,
        env=env,
        capture_output=True,
    )
    elapsed = round((perf_counter_ns() - start) / 1e6, 3)
    # A red report is mandatory for this fixture. A crash must never count as a red report.
    if proc.returncode != int(mode != "login") or not proc.stdout.strip():
        category = proc.stderr.splitlines()[-1].split(b":")[0] if proc.stderr else b"no-stderr"
        raise RuntimeError(mode, proc.returncode, category[:32] if category.isalpha() else "error")
    peak = 0
    if trace:
        (peak,) = [int(s[5:]) for s in proc.stderr.splitlines() if s.startswith(b"peak ")]
    return json.loads(proc.stdout), elapsed, peak


def sample(source: Path, live: Path, combined: bool, trace: bool) -> tuple[dict, dict, dict]:
    reports, times, peaks = {}, {}, {}
    modes = ["both", "cycle", "ui", "login"] if combined else ["ui", "login", "cycle"]
    for mode in modes:
        reports[mode], times[mode], peaks[mode] = command(source, live, mode, trace)
    if combined:
        both = reports.pop("both")
        if both.pop("logins") != reports["login"] or both != reports["ui"]:
            raise ValueError("combined output differs from standalone commands")
    else:
        times["both"] = round(times["ui"] + times["login"], 3)
        peaks["both"] = max(peaks["ui"], peaks["login"])
    if (
        reports["ui"]["cases"] != 164
        or reports["ui"]["unverified_cases"] != 39
        or reports["login"]["inventory"] != {"submissions": 63, "cases": 59, "paired_cases": 4}
        or reports["cycle"]["delta"]["variants"][0]["new_failures"]
        != ["banquets.ru.core-463.paper.selection"]
    ):
        raise ValueError("unexpected reference run")
    return reports, times, peaks


def compare(before: Path, after: Path, count: int) -> dict:
    expected = None
    samples = []
    for i in range(count + 2):
        trace = i == count + 1
        pair = {}
        for arm in (i % 2, 1 - i % 2):
            reports, times, peaks = sample((before, after)[arm], after, bool(arm), trace)
            raw = json.dumps(reports, sort_keys=True, allow_nan=False).encode("ascii")
            if expected is None:
                expected = raw
            if raw != expected:
                raise ValueError("standalone results differ from reference")
            pair[arm] = peaks if trace else times
        if i:
            samples.append(pair)
    traced = samples.pop()
    result = {"sha256": hashlib.sha256(expected).hexdigest()}
    for mode in ("ui", "login", "both", "cycle"):
        raw_pairs = [[pair[j][mode] for j in (0, 1)] for pair in samples]
        medians = [median(row[j] for row in raw_pairs) for j in (0, 1)]
        result[mode] = {
            "pairs_ms": raw_pairs,
            "medians_ms": medians,
            "reduction_pct": round(100 * (1 - medians[1] / medians[0]), 2),
            "peak_bytes": [traced[j][mode] for j in (0, 1)],
        }
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            compare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]))
        )
    )
