"""Report per-process and pooled medians without pooling unlike selector shapes."""

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def summarize(root, labels):
    groups = defaultdict(list)
    for label in labels:
        lines = (root / f"pair274{label}.jsonl").read_text(encoding="utf-8").splitlines()
        reverse = label in ("c", "d")
        within = label in ("b", "d")
        cases = {"refresh-50", "refresh-1000"}
        if not within:
            cases.add("diagnostics")
        expected = {(case, i) for case in cases for i in range(12)}
        for line in lines:
            row = json.loads(line)
            case = row["case"]
            expected.remove((case, row["i"]))
            assert row["first"] == (row["i"] + int(reverse)) % 2
            before, after = row["arms"]
            assert len(before) == len(after) == 2
            for field, a, b in zip(
                ("cycle", "renderer") if case != "diagnostics" else ("fields", "preview"),
                before,
                after,
                strict=True,
            ):
                assert math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0
                groups[case, field].append((a, b))
        assert not expected
    for (case, field), samples in groups.items():
        a, b = zip(*samples, strict=True)
        p95 = math.ceil(0.95 * len(a)) - 1
        print(
            labels,
            case,
            field,
            *[
                round(v, 2)
                for v in (
                    statistics.median(a),
                    statistics.median(b),
                    sorted(a)[p95],
                    sorted(b)[p95],
                    100 * (1 - sum(b) / sum(a)),
                )
            ],
            sum(old > new for old, new in samples),
            len(a),
        )


if __name__ == "__main__":
    for labels in ("ac", "bd"):
        summarize(Path(sys.argv[1]), labels)
