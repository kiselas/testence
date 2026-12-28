"""Recheck the receipts for two independent processes per pair before reporting times."""

import json
import math
import sys
from pathlib import Path
from statistics import median

ORDERS = {f"order{i:02}" for i in range(16)}
STEPS = ["s1", "s2", "s3", "s4"]


def validate(folder):
    receipt = json.loads((folder / "result.json").read_bytes())
    assert receipt["pytest"] == receipt["quality"] == 0
    assert receipt["attempts"] == receipt["form_checks"] == len(ORDERS)
    assert receipt["writes"] == receipt["reads"] == dict.fromkeys(ORDERS, 1)
    assert receipt["results"] == dict.fromkeys(ORDERS, "verified")
    paths = sorted((folder / "runs" / receipt["id"]).glob("run-gw*.jsonl"))
    assert [p.name for p in paths] == [f"run-gw{i}.jsonl" for i in range(4)]
    cases = {}
    for path in paths:
        attempt = None
        for line in path.read_bytes().splitlines():
            row = json.loads(line)
            kind = row["kind"]
            if kind == "test.start":
                assert attempt is None
                attempt = row
                steps, ended, checks, calls = [], [], [], []
            if attempt is None:
                continue
            if kind in {
                "step.start",
                "step.end",
                "assertion",
                "persistence.write",
                "api.request",
                "test.end",
            }:
                for key in ("worker", "attempt_id", "proof_id", "test"):
                    assert row[key] == attempt[key], (kind, key)
            if kind == "step.start":
                steps.append(row["step"])
            elif kind == "step.end":
                assert row["status"] == "ok"
                ended.append(row["step"])
            elif kind == "assertion":
                assert row["outcome"] == "passed"
                checks.append((row["claim_id"], row["assertion_id"], row.get("step")))
            elif kind in {"persistence.write", "api.request"}:
                calls.append((kind, row.get("step"), row["method"], row["status"]))
            elif kind == "test.end":
                assert row["status"] == "passed" and steps == ended == STEPS
                assert checks == [("visible", "a.visible", "s4"), ("stored", "a.stored", None)]
                assert calls == [
                    ("persistence.write", "s2", "POST", 201),
                    ("api.request", None, "GET", 200),
                ]
                assert row["test"] not in cases
                cases[row["test"]] = row["variant_id"]
                attempt = None
        assert attempt is None
    assert set(cases) == {f"test_save.py::test_save[{name}]" for name in ORDERS}
    elapsed = json.loads((folder / "external.json").read_bytes())
    assert math.isfinite(elapsed) and elapsed > 0
    return cases, elapsed


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]) / sys.argv[2]
    first = root / "p0-base"
    reference, _ = validate(first)
    times = []
    for i in range(int(sys.argv[3])):
        pair = []
        for arm in ("base", "check"):
            folder = root / f"p{i}-{arm}"
            for name in ("test_save.py", "plan.json", "forms.json"):
                assert (first / name).read_bytes() == (folder / name).read_bytes(), name
            cases, elapsed = validate(folder)
            assert cases == reference
            pair.append(elapsed)
        times.append(pair)
    gains = [100 * (1 - b / a) for a, b in times]
    print(
        json.dumps(
            {
                "pairs_ms": [[round(t, 1) for t in pair] for pair in times],
                "medians_ms": [round(median(series), 1) for series in zip(*times, strict=True)],
                "savings_pct": [round(g, 2) for g in gains],
                "paired_median_pct": round(median(gains), 2),
                "verified_per_arm": len(times) * len(ORDERS),
            },
            indent=2,
        )
    )
