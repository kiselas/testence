"""Run both comparison paths in fresh processes on saved, synthetic Windows ledgers."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

VARIANTS, ASSERTIONS, BOTH = "--compare-variants", "--compare", "--compare-all"

# The console launcher can spawn Python. In a separate memory series measure
# the interpreter executing the entry point, including imports and rendering.
MEMORY = """
import ctypes, sys
from ctypes import wintypes as w
from testence.cli import main
class Counters(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("faults", w.DWORD), ("peak", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 7)]
measure = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
measure.argtypes = [w.HANDLE, ctypes.POINTER(Counters), w.DWORD]
measure.restype = w.BOOL
c = Counters()
c.cb = ctypes.sizeof(c)
rc = main()
sys.stdout.flush()
if not measure(w.HANDLE(-1), ctypes.byref(c), c.cb):
    raise ctypes.WinError(ctypes.get_last_error())
print(c.peak, file=sys.stderr)
sys.exit(rc)
"""


def execute(left, right, mode, rc, memory):
    exe = (
        [sys.executable, "-c", MEMORY]
        if memory
        else [Path(sys.executable).with_name("testence.exe")]
    )
    args = [*exe, "inspect", right, mode, left, "--json"]
    start = perf_counter()
    p = subprocess.run(args, capture_output=True, timeout=90, check=False)
    ms = round(1000 * (perf_counter() - start), 3)
    assert p.returncode == rc, (mode, p.returncode)
    if memory:
        assert p.stderr.strip().isdigit()
        peak = int(p.stderr)
        assert peak > 0
    else:
        assert not p.stderr
    return json.loads(p.stdout), peak if memory else ms


def measure(label, left, right, changes, observations, repeats):
    times = [[], []]
    memory = [[], []]
    for metric, total in ((times, repeats), (memory, 4)):
        for i in range(total):
            singles = (VARIANTS, ASSERTIONS) if i % 4 in (0, 1) else (ASSERTIONS, VARIANTS)
            order = (BOTH, *singles) if i % 2 else (*singles, BOTH)
            reports = {}
            samples = {}
            for mode in order:
                expected = int(mode == BOTH and changes > 0)
                reports[mode], samples[mode] = execute(
                    left, right, mode, expected, metric is memory
                )
            assert reports[BOTH] == dict(
                changed=bool(changes),
                diagnostic_only=True,
                variants=reports[VARIANTS],
                assertions=reports[ASSERTIONS],
            )
            assert reports[VARIANTS]["preserved"] and not reports[VARIANTS]["changes"]
            bound = reports[ASSERTIONS]
            assert bound["counts"].get("outcome_changed", 0) == changes
            assert bound["baseline"]["observed"] == bound["current"]["observed"] == observations
            if changes:
                assert bound["counts"] == dict(outcome_changed=2, first_failure_changed=1)
                assert {
                    check["assertion_id"]
                    for row in bound["changes"]
                    for check in row.get("assertions", [])
                } == {"banquets.ru.core-455.list", "banquets.ru.core-455.navigation"}
            else:
                assert not bound["changes"]
            combine = max if metric is memory else sum
            metric[0].append(combine([samples[VARIANTS], samples[ASSERTIONS]]))
            metric[1].append(samples[BOTH])
    print(label, "separate / combined", flush=True)
    for name, group in (("ms", times), ("peak MiB", memory)):
        denom = 1 if group is times else 2**20
        print(name, [[round(v / denom, 2) for v in sample] for sample in group])
        print("medians", [round(median(sample) / denom, 2) for sample in group])
    print("saved elapsed %", round(100 * (1 - sum(times[1]) / sum(times[0])), 2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    parser.add_argument("load", type=Path)
    args = parser.parse_args()
    for before, after, changes in (("c-serial", "b-paired", 2), ("h-serial", "i-pairedcss", 0)):
        measure(
            before, args.runs / f"s8295-{before}", args.runs / f"s8295-{after}", changes, 1063, 6
        )
    measure("load", args.load, args.load, 0, 12, 4)


if __name__ == "__main__":
    main()
