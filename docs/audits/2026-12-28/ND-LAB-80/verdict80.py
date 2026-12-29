"""Only attribute a real storage mismatch to the product with an intact gesture."""

import json
import sys
from collections import Counter
from pathlib import Path

from faults80 import changes

import testence
from testence.assurance import evaluate_attempt
from testence.metrics import read_raw_run


def check(path, mode):
    metadata = json.loads((path / "result.json").read_bytes())
    raw = read_raw_run(path / "runs" / metadata["id"])
    counts = Counter()
    for name, expected in [("lost", "violated"), ("offline", "inconclusive")]:
        (write,) = [
            e for e in raw if e["kind"] == "persistence.write" and e["test"].endswith(f"[{name}]")
        ]
        rows = [e for e in raw if e.get("proof_id") == write["proof_id"]]
        i, j = [
            idx
            for idx, e in enumerate(rows)
            if e["kind"] in ("step.start", "step.end") and e.get("step") == write["step"]
        ]
        start, end = rows[i], rows[j]
        assert rows[-1]["kind"] == "test.end" and rows[-1]["status"] == "failed"
        assert evaluate_attempt(rows, rows[-1])["assurance"] == expected
        for label, s, t in changes(start, end):
            altered = rows.copy()
            altered[i], altered[j] = s, t
            status = evaluate_attempt(altered, altered[-1])
            assert (
                status["observed_required_assertions"] == 1 and status["required_assertions"] == 2
            )
            if label == "empty-end":
                assert status["assurance"] == expected
            else:
                counts[name, status["assurance"]] += 1
                if mode == "new":
                    assert status["assurance"] == "unverified"
                    assert any(
                        "a.stored: missing approved browser click" in e
                        for e in status["assurance_reasons"]
                    )
    return counts


if __name__ == "__main__":
    assert __debug__
    source = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    assert mode in ("base", "new")
    assert Path(testence.__file__).resolve().parent.parent == source / mode / "src"
    counts = Counter()
    for i in range(6):
        counts.update(check(source / f"p{i}-new", mode))
    assert sum(counts.values()) == 156
    print(mode, counts)
