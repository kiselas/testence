"""Cross-check every cell including the pilot, then challenge the UI bindings."""

import json
import sys
from pathlib import Path
from statistics import median

from read76 import ARMS, base, cell, results71


def verify(root):
    identity = None
    for series in ("pilot", "probe", "stock", "extra/probe", "extra/stock"):
        folder = root / series
        table = base.read(folder / "times.json") if series != "pilot" else None
        arms = ("base", "dense") if series.startswith("extra/") else ARMS
        pairs = {"extra/probe": 2, "extra/stock": 4}.get(series, 6)
        names = [f"p{i}-{arm}" for i in range(pairs) for arm in arms] if table else ["p0-base"]
        if table:
            assert set(table["results"]) == set(names)
        for name in names:
            stamp, clock, steps = cell(folder, name)
            if identity is None:
                identity = stamp
            assert identity == stamp and len(steps) == 32
            path = folder / name
            receipt = base.read(path / "ci.json")
            quality = receipt["quality"]
            assert (
                quality["mode"] == "assurance"
                and quality["exit_code"] == 0
                and not quality["errors"]
            )
            assert quality["ui_plan"]["id"] == "session.scale"
            assert base.read(path / "result.json")["counts"] == {
                "POST /login": 32,
                "GET /state": 96,
                "GET /form": 32,
                "POST /save": 32,
                "DELETE /state": 32,
            }
            if table:
                row = table["results"][name]
                assert table["identity"] == stamp
                assert (
                    row["through"] == clock["through_ci_ms"] and row["pytest"] == clock["pytest_ms"]
                )
        print(series, len(names) * 32, identity[:3])
        if table:
            for j in range(6):
                samples = [
                    (s[j], key, n)
                    for key, r in table["results"].items()
                    for n, s in r["steps"].items()
                ]
                print("s" + str(j + 1), results71.stats([s[0] for s in samples]), max(samples))
    for arm in ARMS:
        details(root, arm, 6)
    details(root / "extra", "dense", 4)


def details(root, arm, pairs):
    path = root / "stock" / f"p0-{arm}"
    log = path / "runs" / f"session-p0-{arm}" / "run-gw0.jsonl"
    results71.mutate(
        list(map(json.loads, log.read_bytes().splitlines())),
        results71.load_plan(path / "plan.json"),
    )
    for mode, code in (("clean-click", 0), ("clean-api", 10)):
        receipt = base.read(root / "binding" / f"{arm}-{mode}" / "review.json")
        quality = receipt["quality"]
        assert receipt["test"]["exit_code"] == 0
        assert (
            quality["mode"] == "assurance" and quality["exit_code"] == code == receipt["final_exit"]
        )
        errors = [e for e in quality["errors"] if "missing ordered UI action" in e]
        assert len(errors) == (4 if code else 0)
        print(arm, mode, code, len(errors))
    rows = base.read(root / "probe" / f"{arm}.json")
    for key in ("driver", "host", "rpc", "query_ms", "fingerprint"):
        print(arm, key, results71.stats([r[key] for r in rows]))
    print("slowest", max(rows, key=lambda r: r["step"]))
    table = base.read(root / "stock" / "times.json")["results"]
    times = [s[4] for i in range(pairs) for s in table[f"p{i}-{arm}"]["steps"].values()]
    print(arm, "stock s5", results71.stats(times))
    for j in range(6):

        def step(i, schedule):
            return median(s[j] for s in table[f"p{i}-{schedule}"]["steps"].values())

        print(
            arm,
            "step",
            j + 1,
            round(median(step(i, arm) - step(i, "base") for i in range(pairs)), 3),
        )


if __name__ == "__main__":
    assert __debug__
    verify(Path(sys.argv[1]).resolve())
