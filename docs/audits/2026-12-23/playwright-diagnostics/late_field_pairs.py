"""Aggregate independent clean stand runs in opposite order."""

import json
import math
import sys
from pathlib import Path
from statistics import median

from late_field import CREATE, LINK, report, validate


def verify_actions(events):
    assert [e["kind"] for e in events] == [
        "step.start",
        "step.end",
        "step.start",
        "step.end",
        "step.start",
        "assertion",
        "step.end",
        "step.start",
        "assertion",
        "step.end",
    ]
    assert len({e["test"] for e in events}) == 1
    assert len({events[i]["step"] for i in (0, 2, 4, 7)}) == 4
    for i, j, name, target in (
        (2, 3, "click", LINK),
        (4, 6, "expect_visible", CREATE),
        (7, 9, "expect_enabled", CREATE),
    ):
        assert events[i]["target"] == target.describe()
        assert not events[i]["weakenings"]
        assert all(e["step"] == events[i]["step"] for e in events[i : j + 1])
        for at, dispatch in ((i, "not_called"), (j, "returned")):
            op = events[at]["operation"]
            assert op["method"] == name and op["dispatch"] == dispatch
            assert op["producer"] == f"testence.dsl.steps.Actions.{name}"
            assert op["engine_type"] == "testence.engine.playwright_cdp.PlaywrightCdpEngine"


def read(root, reverse, *, compare=False):
    rows = json.loads((root / "samples.json").read_text(encoding="utf-8"))
    path = root / "steps/run.jsonl"
    validate(path, rows)
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 10 * len(rows)
    for i, row in enumerate(rows):
        batch = events[10 * i : 10 * i + 10]
        assert batch[0]["test"] == row["case"]
        verify_actions(batch)
    n, remainder = divmod(len(rows), 8 if compare else 4)
    assert n and not remainder
    expected = [
        (i, arm ^ (i % 2) ^ reverse, kind)
        for i in range(n)
        for arm in (0, 1)
        for kind in ("fresh", "repeat")
    ]
    if compare:
        assert n % 4 == 0
        pattern = (2, 3, 1, 0) if reverse else (0, 1, 3, 2)
        expected = [
            (i, (i + j) % 4, kind)
            for i in range(n)
            for j in pattern
            for kind in ("fresh", "repeat")
        ]
    assert [(r["pair"], r["side"], r["kind"]) for r in rows] == expected
    frames = any("read" in row for row in rows)
    for r in rows:
        if frames:
            assert r["read"] == ("frame" if r["side"] % 2 else "none")
        assert r["case"] == f"{r['pair']}-{r['side']}-{r['kind']}"
        assert r["trusted"] == 1 and 0 < r["remaining"] <= 10000
        if compare:
            assert r["built"] is (r["side"] >= 2)
            assert (r["remaining"] == 10000) is (r["side"] % 2 == 0)
        assert r["cycle"] >= r["total"] >= r["click"] > 0
        assert 0 < r["mount"] <= r["event"]
        assert math.isclose(r["event"] - r["mount"], r["lag"])
        assert math.isclose(r["load"] + r["click"] + r["result"], r["cycle"])
    return rows


def combine(left, right):
    assert left.resolve() != right.resolve()
    a, b = read(left, 0), read(right, 1)
    assert len(a) == len(b)
    rows = a + b
    summary(rows)


def summary(rows):
    print("verified", len(rows))
    report(rows)
    for kind in ("fresh", "repeat"):
        arms = [[r for r in rows if r["side"] == s and r["kind"] == kind] for s in (0, 1)]
        for field in ("click", "total", "cycle"):
            x, y = [[r[field] for r in arm] for arm in arms]
            print(
                kind,
                field,
                "p95",
                *[round(sorted(v)[math.ceil(len(v) * 0.95) - 1], 1) for v in (x, y)],
                "gain",
                round(100 * (1 - sum(y) / sum(x)), 2),
            )
        print(kind, "mount", *[round(median(r["mount"] for r in arm), 1) for arm in arms])


if __name__ == "__main__":
    combine(*map(Path, sys.argv[1:]))
