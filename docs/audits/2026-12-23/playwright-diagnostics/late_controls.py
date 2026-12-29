"""Negative controls on copies of the synthetic event stream only."""

import json
import sys
from copy import deepcopy
from pathlib import Path

from late_field_pairs import read, verify_actions


def controls(root, reverse):
    folder = root / "field"
    rows = read(folder, reverse, compare=True)
    records = [
        json.loads(line)
        for line in (folder / "steps/run.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    detected = 0
    for i in range(len(rows)):
        clean = records[10 * i : 10 * i + 10]
        verify_actions(clean)
        for pos, key, value in (
            (2, "target", "css='a'"),
            (4, "target", "role='button'"),
            (7, "target", "role='heading'"),
            (2, "weakenings", ["force"]),
            (3, "operation.dispatch", "not_called"),
            (3, "operation.producer", "api.post"),
            (2, "operation.engine_type", "mock"),
            (5, "step", clean[2]["step"]),
            (8, "step", clean[4]["step"]),
            (6, "operation.method", "expect_enabled"),
            (4, "kind", "api.request"),
            (8, "test", "different-case"),
        ):
            events = deepcopy(clean)
            record = events[pos]
            if key.startswith("operation."):
                record = record["operation"]
                key = key.split(".")[1]
            record[key] = value
            try:
                verify_actions(events)
            except AssertionError:
                detected += 1
            else:
                raise RuntimeError(f"Undetected change at {pos} {key}")
    assert detected == 12 * len(rows)
    return detected


if __name__ == "__main__":
    assert len(sys.argv) == 3
    print("detected", sum(controls(Path(folder), i) for i, folder in enumerate(sys.argv[1:])))
