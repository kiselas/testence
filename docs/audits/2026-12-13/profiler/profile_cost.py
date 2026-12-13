"""Separate cost of processing preloaded sanitized events from reading the run."""

import argparse
import json
import statistics
import time
from pathlib import Path

from testence.metrics import load_run
from testence.profiling import summarize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    events = load_run(args.run)
    samples = {"read": [], "profile": []}
    for _ in range(40):
        start = time.perf_counter()
        profile = summarize(events, limit=3)
        samples["profile"].append((time.perf_counter() - start) * 1000)
        if (
            profile["steps"] != 1000
            or profile["unpaired_or_invalid"]
            or profile["source_candidates"] != 1
        ):
            raise AssertionError("all 1000 steps and exactly one static site required")
        start = time.perf_counter()
        batch = load_run(args.run)
        samples["read"].append((time.perf_counter() - start) * 1000)
        if len(batch) != len(events):
            raise AssertionError("ledger changed")
    result = {
        "n": 40,
        "steps": 1000,
        "events": len(events),
        "ms": {
            k: {"p50": round(statistics.median(v), 3), "p95": round(sorted(v)[37], 3)}
            for k, v in samples.items()
        },
    }
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
