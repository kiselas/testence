"""Measure an existing synthetic run without touching its ledgers or replaying tests.

Run the time and memory modes in separate fresh processes. Tracing allocations
changes timings. Use the same input directory on both sides of a comparison.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import tracemalloc
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--source", type=Path, default=Path("src"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--memory", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.source.resolve()))
    import testence
    from testence import kernels
    from testence.evidence.reconcile import reconcile_events
    from testence.metrics import read_raw_run
    from testence.timing_workload import describe

    assert Path(testence.__file__).resolve().parent.parent == args.source.resolve()
    result = {"backend": kernels.active_backend(), "run": args.run.name, "phases": {}}

    def phase(name, callback, *params):
        if args.memory:
            tracemalloc.reset_peak()
            start = tracemalloc.get_traced_memory()[0]
        else:
            start = time.perf_counter_ns()
        value = callback(*params)
        if args.memory:
            after, peak = tracemalloc.get_traced_memory()
            sample = dict(peak_bytes=peak, increase_bytes=peak - start, retained_bytes=after)
        else:
            sample = dict(ms=round((time.perf_counter_ns() - start) / 1e6, 3))
        result["phases"][name] = sample
        return value

    if args.memory:
        tracemalloc.start()
    raw = phase("read", read_raw_run, args.run)
    events = phase("reconcile", reconcile_events, raw)
    workload = phase("compare_input", describe, raw, events)
    if args.memory:
        tracemalloc.stop()

    # Keep verification and JSON encoding outside all measurement intervals.
    assert not workload["issues"], workload["issues"]
    assert workload["workers"] == 4 and workload["verified"] == workload["attempts"] > 0
    assert workload["required"] == workload["confirmed"] > 0
    result.update(raw=len(raw), logical=len(events), workload=workload)
    for name, stream in (("raw", raw), ("logical", events)):
        h = hashlib.sha256()
        for event in stream:
            h.update(json.dumps(event, sort_keys=True, separators=(",", ":")).encode())
            h.update(b"\n")
        result[name + "_sha256"] = h.hexdigest()
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(args.run.name, len(raw), result["phases"], flush=True)


if __name__ == "__main__":
    main()
