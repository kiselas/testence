"""Count leaf click and fill operations by attempt without reading any displayed labels."""

import json
import sys
from collections import Counter
from pathlib import Path

from testence.metrics import load_run

KEYS = ("project_id", "case_id", "variant_id", "attempt_id", "proof_id", "worker")
METHODS = ("click", "fill")


def audit(path):
    events = load_run(path)
    assert not events[-1].get("integrity_errors") and events[-1]["run_status"] in (
        "failed",
        "passed",
    )
    steps, waits = Counter(), Counter()
    opened, starts, samples, closed = {}, set(), set(), set()
    for e in events:
        kind = e["kind"]
        if kind not in ("step.start", "step.end", "test.start", "test.end", "test.waits"):
            continue
        key = tuple(e[k] for k in KEYS)
        if kind == "test.start":
            assert key not in starts
            starts.add(key)
            continue
        assert key in starts and key not in closed
        if kind == "test.end":
            closed.add(key)
        elif kind == "test.waits":
            assert key not in samples
            samples.add(key)
            for name in METHODS:
                waits[key, name] = e["by_op"].get(name, {}).get("n", 0)
        elif (name := e.get("operation", {}).get("method")) in METHODS:
            ident = key, e["step"]
            if kind == "step.start":
                assert ident not in opened and not e["weakenings"]
                opened[ident] = e["operation"]
            else:
                op = e["operation"]
                assert opened.pop(ident) == {**op, "dispatch": "not_called"}
                assert op["dispatch"] == "returned" and e["status"] == "ok" and not e["children"]
                steps[key, name] += 1
    assert not opened and starts == samples == closed
    gap = {}
    for key in sorted(starts):
        row = {m: steps[key, m] - waits[key, m] for m in METHODS}
        if any(row.values()):
            assert key[1] not in gap
            gap[key[1]] = row
    print(
        json.dumps(
            {
                "run": path.name,
                "attempts": len(starts),
                "counts": {
                    m: [sum(c[key, m] for key in starts) for c in (steps, waits)] for m in METHODS
                },
                "delta": gap,
            }
        )
    )


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        audit(Path(arg))
