"""Only perturb copies of complete, passing, four-worker ledgers in memory."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from faults80 import CASES, changes

import testence
from testence.metrics import read_raw_run
from testence.timing import compare, load


def audit(path, mode):
    result = json.loads((path / "result.json").read_bytes())
    assert result["pytest"] == result["quality"] == 0 and set(result["results"]) == set(CASES)
    folder = path / "runs" / result["id"]
    events = read_raw_run(folder)
    first = load(folder, include_workload=True)
    reference = first["workload"]
    assert reference["verified"] == reference["workers"] == 4 and not reference["issues"]
    assert reference["required"] == reference["confirmed"] == 8
    accepted = damaged = 0
    for name in CASES:
        (write,) = [
            e
            for e in events
            if e["kind"] == "persistence.write" and e["test"].endswith(f"[{name}]")
        ]
        i, j = [
            idx
            for idx, e in enumerate(events)
            if e.get("proof_id") == write["proof_id"]
            and e.get("step") == write["step"]
            and e["kind"] in ("step.start", "step.end")
        ]
        for label, s, t in changes(events[i], events[j]):
            altered = events.copy()
            altered[i], altered[j] = s, t
            with patch("testence.metrics.read_raw_run", return_value=altered) as read:
                second = load(folder, include_workload=True)
                read.assert_called_once_with(folder)
            report = compare(first, second)["workload"]
            after = report["after"]
            assert not report["differences"] and first["wall_ms"] == second["wall_ms"]
            if label == "empty-end":
                assert report["wall_change_pct"] == 0 and after == reference
                continue
            damaged += 1
            if report["wall_change_pct"] is not None:
                assert report["wall_change_pct"] == 0 and after == reference
                accepted += 1
            else:
                assert after["issues"] == ["assurance_gap"]
                assert after["required"] == 8 and after["confirmed"] == 7 and after["verified"] == 3
    assert events == read_raw_run(folder)
    print(mode, "damaged", damaged, "comparable", accepted)
    assert damaged == 52 and accepted == (52 if mode == "base" else 0)


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    assert mode in ("base", "new")
    assert Path(testence.__file__).resolve().parent.parent == root / "pairs" / mode / "src"
    audit(root / "valid", mode)
