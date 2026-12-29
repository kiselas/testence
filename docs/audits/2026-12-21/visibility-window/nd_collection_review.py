"""Audit local menu attempts and join text timing receipts to engine counters."""

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

from testence.comparison import compare_runs
from testence.metrics import load_run

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nextdish-role"))
from review import snapshot  # noqa: E402


def join(groups, events, mode):
    attempts = [e for e in events if e["kind"] == "test.end"]
    assert len(groups) == len(attempts) == 23
    assert len({e["nodeid"] for e in attempts}) == len(attempts)
    assert Counter(e["assurance"] for e in attempts)["verified"] == 22
    samples = []
    for group, end in zip(groups, attempts, strict=True):
        assert group["mode"] == mode
        assert group["nodeid"] == end["nodeid"]
        rows = group["samples"]
        log = [e for e in events if e.get("proof_id") == end["proof_id"]]
        text = {
            e["step"]: e["assertion_id"]
            for e in log
            if e["kind"] == "assertion" and e["oracle_kind"] == "ui" and "text" in e["expected"]
        }
        ends = {e["step"]: e["status"] for e in log if e["kind"] == "step.end"}
        assert len({s["step"] for s in rows}) == len(rows)
        assert {s["step"]: s["assertion"] for s in rows if s["assertion"]} == text
        counters = [
            e["by_op"].get("expect_text")
            for e in events
            if e["kind"] == "test.waits" and e.get("proof_id") == end["proof_id"]
        ]
        assert len(counters) == 1
        counts = (counters[0] or {}).get("outcomes", {})
        assert Counter(s["status"] for s in rows) == {k: v["n"] for k, v in counts.items()}
        for s in rows:
            assert ends[s["step"]] == ("ok" if s["status"] == "ok" else "fail")
            assert s["choices"] == 1 and s["combined"] is (mode == "combined")
            assert s["ns"] > 0 and s["reads"] >= 1
            assert 0 <= s["completed"] <= s["reads"]
            if s["status"] == "ok":
                assert s["completed"] == (2 if mode == "two" else 1)
            if mode == "two" and s["status"] == "ok":
                assert s["reads"] >= 2
        samples.extend(rows)
    assert Counter(s["status"] for s in samples) == {"ok": 180, "failed": 1}
    assert sum(bool(s["assertion"]) for s in samples) == 59
    return samples


def checked(path, trace, mode):
    steps, clicks = snapshot(path)
    events = load_run(path)
    groups = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    rows = join(groups, events, mode)
    for fault in ("missing", "extra", "status", "mode", "zero", "wrong_test", "no_binding"):
        bad = deepcopy(groups)
        group = next(g["samples"] for g in bad if g["samples"])
        if fault == "missing":
            group.pop()
        elif fault == "extra":
            group.append(group[0])
        elif fault == "status":
            group[0]["status"] = "error"
        elif fault == "mode":
            group[0]["combined"] = not group[0]["combined"]
        elif fault == "zero":
            group[0]["reads"] = 0
        elif fault == "wrong_test":
            bad[0]["nodeid"] = bad[1]["nodeid"]
        else:
            next(r for g in bad for r in g["samples"] if r["assertion"])["assertion"] = None
        try:
            join(bad, events, mode)
        except AssertionError:
            continue
        raise AssertionError(f"missed {fault}")
    for verdict in ("ok", "failed"):
        subset = [r for r in rows if r["status"] == verdict]
        times = sorted(r["ns"] / 1e6 for r in subset)
        print(
            mode,
            verdict,
            len(times),
            "total / p50 / p95 ms",
            *[
                round(v, 2)
                for v in (
                    sum(times),
                    statistics.median(times),
                    times[math.ceil(0.95 * len(times)) - 1],
                )
            ],
            "reads",
            sum(r["reads"] for r in subset),
            "completed",
            sum(r["completed"] for r in subset),
            "calls without expired probes",
            sum(r["reads"] == r["completed"] for r in subset),
        )
    return (
        steps,
        {(*k[:2], k[-1]): v[1] for k, v in clicks.items()},
        [
            (
                s["kind"],
                s["exact"],
                s["status"],
                s["ns"],
                s["reads"] - s["completed"],
                s["step"],
                s["assertion"],
            )
            for s in rows
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    base, now = [args.suite / "runs" / name for name in (args.before, args.after)]
    traces = args.suite / ".local" / "tmp"
    left = checked(base, traces / (args.before + "-text.jsonl"), "two")
    right = checked(now, traces / (args.after + "-text.jsonl"), "combined")
    assert left[0] == right[0], "step mismatch"
    assert left[1] == right[1], "post-click diagnostic mismatch"
    pairs = list(zip(left[2], right[2], strict=True))
    assert all(x[:3] == y[:3] and x[5:] == y[5:] for x, y in pairs), "text read shape changed"
    ready = [(x[3], y[3]) for x, y in pairs if x[2] == "ok" and not x[4] and not y[4]]
    print(
        "both without expired probes",
        len(ready),
        "ms",
        [round(sum(pair[i] for pair in ready) / 1e6, 2) for i in (0, 1)],
        "combined wins",
        sum(a > b for a, b in ready),
    )
    print("equal steps, click fingerprints and text call shapes, fourteen corruptions rejected")
    report = compare_runs(base, now)
    for side in ("baseline", "current"):
        assert report[side]["observed"] == report[side]["required"] == 97
    print("strict differences", report["counts"])
    assert not report["changes"], "changed assertions or variants"


if __name__ == "__main__":
    main()
