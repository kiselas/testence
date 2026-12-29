"""Report cycle costs by phase, keeping all slow observations in the paired totals."""

import sys
from pathlib import Path
from statistics import median

from snapshots import checks

phases = checks.phases


def parts(root, size):
    slots = ("navigation", "fill", "updated", "previews", "click", "saved", "remainder")
    arms = [[], []]
    for reverse in (0, 1):
        path = root / f"direct{size}-{reverse}Wire"
        rows = phases.lines(path / "cycles.jsonl")
        py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
        steps = list(phases.intervals(py, node))
        for j, row in enumerate(rows):
            batch = steps[35 * j : 35 * j + 35]
            assert [(s["case"], s["step"]) for s in batch] == [
                (row["case"], f"s{k}") for k in range(1, 36)
            ]
            arm = row["arm"] ^ reverse
            assert arm == row["variant"]
            if row["fault"] != "ok" or row["i"] < 0:
                continue
            times = [s["wall"] for s in batch]
            rest = row["cycle"] - sum(times)
            assert rest >= 0
            pieces = (*times[:3], sum(times[3:33]), *times[33:], rest)
            assert len(pieces) == len(slots) and abs(sum(pieces) - row["cycle"]) < 0.001
            arms[arm].append(pieces)
    assert len(arms[0]) == len(arms[1]) == 40
    print("phases", size, "sums delta, paired median, steps/groups >=300 ms")
    for i, name in enumerate(slots):
        a, b = ([r[i] for r in side] for side in arms)
        diff = [y - x for x, y in zip(a, b, strict=True)]
        print(
            name,
            round(sum(diff), 2),
            round(median(diff), 2),
            [sum(t >= 300 for t in values) for values in (a, b)],
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for size in (2, 100):
        parts(Path(sys.argv[1]), size)
