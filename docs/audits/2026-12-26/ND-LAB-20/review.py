"""Challenge the UI/API boundary on copies, then compare paired complete cycles."""

import sys
from copy import deepcopy
from pathlib import Path
from statistics import median, quantiles

from cycle import lines, verify


def review(path, reverse):
    rows = lines(path / "cycles.jsonl")
    log = lines(path / "binding/run.jsonl")
    expected = []
    for n in (100, 2) if reverse else (2, 100):
        for i in range(-1, 12):
            first = (i + i // 2 + reverse) % 2
            expected.extend(f"ok-{n}-{i}-{arm}" for arm in (first, 1 - first))
    assert [r["case"] for r in rows] == expected + ["lost", "neighbor", "wrong-ui", "ambiguous"]
    verify(log, rows)
    row = next(r for r in rows if r["case"] == "ok-100-0-1")
    original = [e for e in log if e["test"] == row["case"]]
    verify(original, [row])
    for defect in ("omit-ui", "relabel", "skip-click", "omit-api", "duplicate", "unbound"):
        copy = deepcopy(original)
        _, persisted, saved = [e for e in copy if e["kind"] == "assertion"]
        if defect == "omit-ui":
            copy.remove(saved)
        elif defect == "relabel":
            saved["oracle_kind"] = "api"
        elif defect == "skip-click":
            copy[:] = [e for e in copy if e.get("step") != "s4"]
        elif defect == "omit-api":
            copy.remove(persisted)
        elif defect == "duplicate":
            copy.append(persisted)
        else:
            next(e for e in copy if e["kind"] == "oracle")["operation"]["matching_requests"] = 0
        try:
            verify(copy, [row])
        except AssertionError:
            continue
        raise AssertionError(f"accepted {defect}")
    print(path.name, len(rows), "checked, 6 alterations rejected")
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1])
    runs = [review(root / name, reverse) for reverse, name in enumerate(("A", "B"))]
    for size in (2, 100):
        batches = [
            [r for rows in runs for r in rows if r["n"] == size and r["i"] >= 0 and r["arm"] == arm]
            for arm in (0, 1)
        ]
        assert all(len(batch) == 24 for batch in batches)
        assert all(a["i"] == b["i"] and a["key"] == b["key"] for a, b in zip(*batches, strict=True))
        for key in ("save", "cycle"):
            a, b = [[r[key] for r in batch] for batch in batches]
            print(
                size,
                key,
                "p50/p95/total",
                [
                    [
                        round(v, 2)
                        for v in (median(t), quantiles(t, n=20, method="inclusive")[-1], sum(t))
                    ]
                    for t in (a, b)
                ],
                "delta %",
                round(100 * (sum(b) / sum(a) - 1), 2),
                "faster",
                sum(y < x for x, y in zip(a, b, strict=True)),
            )
