"""Count numeric lifecycle samples in local serial ND-058 journals, without payloads."""

import json
import statistics
import sys
from pathlib import Path


def summarize(root):
    cutoff = (root / "s8296-b-repeat" / "run.jsonl").stat().st_mtime_ns
    times = []
    overhead = []
    failed = 0
    files = 0
    for source in root.glob("*/run.jsonl"):
        if source.stat().st_mtime_ns > cutoff:
            continue
        files += 1
        context = []
        with source.open("rb") as stream:
            for raw in stream:
                if b"lifecycle_phase" not in raw:
                    continue
                event = json.loads(raw)
                if event.get("kind") != "note":
                    continue
                phase = event.get("lifecycle_phase")
                if phase == "browser.process_close":
                    times.append(event["duration_ms"])
                    failed += int(event.get("ok") is not True)
                if event.get("ok") is True and (event.get("nested_in"), phase) in {
                    ("browser.worker_start", "context.create"),
                    ("browser.worker_start", "context.configure"),
                    ("browser.worker_close", "context.close"),
                }:
                    context.append((phase, event["duration_ms"]))
        if [k for k, _ in context] == ["context.create", "context.configure", "context.close"]:
            overhead.append(sum(ms for _, ms in context))
    print("journals", files, "process closes", len(times), "not OK", failed)
    print("median", statistics.median(times), "top two", sorted(times)[-2:])
    print("above 1000 ms", sum(t > 1000 for t in times))
    print("worker context triples", len(overhead), "median ms", statistics.median(overhead))


if __name__ == "__main__":
    summarize(Path(sys.argv[1]) / "runs")
