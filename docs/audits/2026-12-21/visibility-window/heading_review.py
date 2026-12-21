"""Attribute heading timings only after matching the complete local menu ledger."""

import json
import math
import statistics
import sys
from copy import deepcopy
from pathlib import Path

from dish_review import identity, measurement, percentile
from menu_visibility import resolve
from review import snapshot

from testence.comparison import compare_runs
from testence.metrics import load_run


def check(events, groups, mode):
    attempts = [e for e in events if e["kind"] == "test.end"]
    assert len(attempts) == len(groups) == 23
    assert len({end["nodeid"] for end in attempts}) == len(attempts)
    assert sum(e["assurance"] == "verified" for e in attempts) == 22
    steps = {k: v for k, v in resolve(events).items() if v[0] != "other"}
    seen = {}
    for group, end in zip(groups, attempts, strict=True):
        assert group["nodeid"] == end["nodeid"] and group["mode"] == mode
        for obs in group["samples"]:
            key = (*identity(end)[:2], obs["step"])
            assert key not in seen and key in steps
            path, step, prev = steps[key]
            assert obs["secondary"] is (path == "storefront")
            assert obs["login"] is (path == "login")
            assert obs["fresh"] is (path != "login")
            assert len(obs["marks"]) == 1
            elapsed, until, lag, err, _, _, _ = measurement(obs)
            assert elapsed <= step + 0.2 and 0 < obs["prior"] <= prev + 0.2
            assert obs["before"] >= obs["prior"]
            m = obs["metrics"]
            assert all(
                type(m[k]) is int
                for k in ("titles", "all", "collapsed", "scripts", "resources", "bytes")
            )
            assert all(math.isfinite(obs[k]) for k in ("origin", "elapsed", "prior", "before"))
            assert m["titles"] == 1
            assert (m["all"], m["collapsed"]) == ((2, 1) if path == "storefront" else (1, 0))
            assert m["dev"] is (mode == "dev") and m["built"] is (mode == "built")
            assert 0 < m["scripts"] <= m["resources"] and m["bytes"] >= 0
            origin = obs["origin"]
            assert 0 <= m["response"] <= m["dcl"] and m["dcl"] > 0
            assert origin + m["dcl"] <= err
            assert 0 < m["lastScript"] <= elapsed - origin + err + 5
            if path != "login":
                assert -obs["before"] - err <= origin
            assert obs["marks"][0][0] >= -obs["before"] - err
            thread = m.get("thread")
            if thread is not None:
                assert thread["supported"] is True
                assert 0 <= thread["overlap"] <= min(1, thread["long"])
                assert (thread["remaining"] is not None) == bool(thread["overlap"])
                for field in ("timer", "frame", "remaining"):
                    value = thread[field]
                    assert value is None or (math.isfinite(value) and value >= 0)
            seen[key] = dict(
                path=path,
                thread=thread,
                both=prev + step,
                engine=obs["prior"] + elapsed,
                recorded=prev + step - obs["prior"] - elapsed,
                prior=prev,
                dcl=m["dcl"],
                until=until,
                lag=lag,
                error=err,
                scripts=m["scripts"],
                bytes=m["bytes"],
                resources=m["resources"],
                response=m["response"],
            )
    assert seen.keys() == steps.keys() and len(seen) == 31
    return seen


def controls(events, groups, mode):
    for fault in (
        "identity",
        "dropped",
        "duplicate",
        "missing",
        "wrong tab",
        "mode",
        "stale",
        "dcl",
        "scripts",
        "hidden title",
        "invalid duration",
        "late",
    ):
        bad = deepcopy(groups)
        rows = next(g["samples"] for g in bad if any(not s["login"] for s in g["samples"]))
        row = next(s for s in rows if not s["login"])
        if fault == "identity":
            bad[0]["nodeid"] = bad[1]["nodeid"]
        elif fault == "dropped":
            rows.remove(row)
        elif fault == "duplicate":
            rows.append(row)
        elif fault == "missing":
            row["marks"] = []
        elif fault == "wrong tab":
            row["secondary"] = not row["secondary"]
        elif fault == "mode":
            row["metrics"]["built"] = not row["metrics"]["built"]
        elif fault == "stale":
            row["fresh"] = False
        elif fault == "dcl":
            row["metrics"]["dcl"] = 0
        elif fault == "scripts":
            row["metrics"]["scripts"] = 0
        elif fault == "hidden title":
            row["metrics"]["titles"] += 1
        elif fault == "invalid duration":
            row["before"] = math.inf
        else:
            row["marks"] = [[row["elapsed"] + 10, True]]
        try:
            check(events, bad, mode)
        except AssertionError:
            continue
        raise AssertionError(f"accepted {fault}")
    print("twelve corrupted heading receipts rejected")


def describe(rows):
    for path in ("dashboard", "login", "storefront", "all"):
        group = [r for r in rows if r["path"] == path or path == "all"]
        print(
            path,
            len(group),
            "total ms",
            round(sum(r["both"] for r in group), 2),
            "p95",
            round(percentile([r["both"] for r in group]), 2),
            "max error",
            round(max(r["error"] for r in group), 2),
            "engine ms",
            round(sum(r["engine"] for r in group), 2),
            "lag ms",
            round(sum(r["lag"] for r in group), 2),
        )
        print(
            "medians",
            *[
                round(statistics.median(r[k] for r in group), 2)
                for k in (
                    "prior",
                    "response",
                    "dcl",
                    "until",
                    "lag",
                    "scripts",
                    "resources",
                    "bytes",
                )
            ],
        )
        if any(r["thread"] is not None for r in group):
            assert all(r["thread"] is not None for r in group)
            for field in ("timer", "frame", "remaining"):
                samples = [
                    (r["thread"][field], r["lag"]) for r in group if r["thread"][field] is not None
                ]
                if samples:
                    print(
                        path,
                        field,
                        len(samples),
                        "median",
                        round(statistics.median(v for v, _ in samples), 2),
                        "lag minus marker median",
                        round(statistics.median(lag - v for v, lag in samples), 2),
                    )


def verify(suite, n, mode):
    run = f"nd058-{n}"
    path = suite / "runs" / run
    events = load_run(path)
    steps, clicks = snapshot(path)
    trace = suite / ".local" / "tmp" / f"{run}-head.jsonl"
    groups = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    result = check(events, groups, mode)
    controls(events, groups, mode)
    describe(list(result.values()))
    return steps, {(*k[:2], k[-1]): v[1] for k, v in clicks.items()}, result


def main(suite, numbers):
    assert numbers and len(set(numbers)) == len(numbers)
    pooled = []
    for old, new in zip(numbers[::2], numbers[1::2], strict=True):
        left = verify(suite, old, "dev")
        right = verify(suite, new, "built")
        assert left[0] == right[0], "step mismatch"
        assert left[1] == right[1], "post-click diagnostic mismatch"
        a, b = left[2], right[2]
        assert a.keys() == b.keys()
        pairs = [(a[k], b[k]) for k in a]
        assert all(x["path"] == y["path"] for x, y in pairs)
        assert all((x["thread"] is None) == (y["thread"] is None) for x, y in pairs)
        pooled.extend(pairs)
        print("wins", sum(x["both"] > y["both"] for x, y in pairs))
    for side in range(2):
        print("pooled", side)
        describe([{**p[side], "thread": None} for p in pooled])
    changes = []
    for old, new in zip(numbers[::2], numbers[1::2], strict=True):
        report = compare_runs(suite / "runs" / f"nd058-{old}", suite / "runs" / f"nd058-{new}")
        for key in ("baseline", "current"):
            assert report[key]["observed"] == report[key]["required"] == 97
        print("strict differences", old, new, report["counts"])
        changes.extend(report["changes"])
    assert not changes, "changed assertions or variants"


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
