"""Cross delivery and preflight effects in the same paired blocks."""

import math
import sys
from pathlib import Path
from statistics import median

from late_field_pairs import read, summary


def compare(left, right):
    assert left.resolve() != right.resolve()
    series = [
        read(folder / "field", reverse, compare=True)
        for reverse, folder in enumerate((left, right))
    ]
    assert len(series[0]) == len(series[1])
    assert len({("read" in row) for rows in series for row in rows}) == 1
    if "read" in series[0][0]:
        print("preflight frame")
    costs = []
    for folder in (left, right):
        build, preview = [
            int((folder / f"{key}-ms.txt").read_text(encoding="utf-8-sig"))
            for key in ("build", "preview")
        ]
        assert build > 0 and preview > 0
        costs.append(build + preview)
        print("build", build, "preview", preview)
    for i, j in ((0, 2), (1, 3), (0, 1), (2, 3)):
        print("compare", i, j)
        rows = [dict(r, side=int(r["side"] == j)) for s in series for r in s if r["side"] in (i, j)]
        summary(rows)
        for kind in ("fresh", "repeat"):
            for s in series:
                print(
                    kind,
                    "per series",
                    *[
                        round(sum(r["cycle"] for r in s if r["side"] == k and r["kind"] == kind), 1)
                        for k in (i, j)
                    ],
                )
            groups = [
                [r for r in rows if r["kind"] == kind and r["side"] == side] for side in (0, 1)
            ]
            print(kind, "scripts", *[median(r["scripts"] for r in arm) for arm in groups])
            if j - i == 2:
                x, y = [sum(r["cycle"] for r in arm) / len(arm) for arm in groups]
                if x > y:
                    print(
                        kind,
                        "saved ms",
                        round(x - y, 1),
                        "break even",
                        math.ceil(max(costs) / (x - y)),
                    )


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
