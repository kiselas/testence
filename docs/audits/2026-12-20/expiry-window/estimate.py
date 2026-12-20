"""Read local ND-058 run durations. This is a feasibility estimate, never a proof verdict."""

import json
import math
import sys
from pathlib import Path

REPORT = "training-admin.ru.core-266"
INTENT = "Дождаться настоящего окончания срока последней из трёх подписанных ссылок"
CART = {f"cart.ru.core-{n}" for n in range(146, 156)}
MENU = {f"public-menu.ru.core-{n}" for n in (*range(122, 129), 130, 135, 136, 137, 138)}
TRIAL = CART | MENU


def require(condition):
    if not condition:
        raise ValueError("Expected one complete local run with all trial cases after expiry")


def duration(event):
    ms = event["duration_ms"]
    require(type(ms) in {int, float} and math.isfinite(ms) and ms > 0)
    return ms


def identity(event):
    return event["case_id"], event["variant_id"], event["attempt_id"]


def measure(events):
    end = events[-1]
    require(end["kind"] == "run.end")
    require(
        all(
            end[k] == 0
            for k in (
                "collection_errors",
                "broken",
                "skipped",
                "aborted",
                "not_run",
                "reruns",
                "deselected",
            )
        )
    )
    require(all(e["worker"] == "controller" and e["run"] == end["run"] for e in events))
    (start,) = [
        e
        for e in events
        if e["kind"] == "step.start" and e.get("case_id") == REPORT and e.get("intent") == INTENT
    ]
    (stop,) = [
        e
        for e in events
        if e["kind"] == "step.end"
        and e.get("case_id") == REPORT
        and identity(e) == identity(start)
        and e["step"] == start["step"]
    ]
    ends = [e for e in events if e["kind"] == "test.end"]
    (report,) = [e for e in ends if e["case_id"] == REPORT]
    require(
        start["seq"] < stop["seq"] < report["seq"]
        and stop["status"] == "ok"
        and report["status"] == "passed"
    )
    require(identity(report) == identity(start) and duration(stop) <= duration(report))
    checks = [e for e in events if e["kind"] == "assertion" and e.get("case_id") == REPORT]
    require(len(checks) == len({e["assertion_id"] for e in checks}) == 37)
    require(all(e["outcome"] == "passed" and identity(e) == identity(report) for e in checks))
    beginnings = [e for e in events if e["kind"] == "test.start" and e.get("case_id") in TRIAL]
    starts = {identity(e): e["seq"] for e in beginnings}
    require(len(beginnings) == len(starts) == len(TRIAL))
    sample = [e for e in ends if e["case_id"] in TRIAL]
    require(len(sample) == len(TRIAL) and {e["case_id"] for e in sample} == TRIAL)
    for e in sample:
        module = "test_cart.py" if e["case_id"] in CART else "test_public_menu.py"
        require(e["nodeid"].startswith(module + "::") and e["variant_id"] == "default")
        require(report["seq"] < starts.get(identity(e), 0) < e["seq"])
        require(e["status"] in {"passed", "failed"})
    cart = sum(duration(e) for e in sample if e["case_id"] in CART)
    menu = sum(duration(e) for e in sample if e["case_id"] in MENU)
    ceiling = min(duration(stop), cart + menu)
    return {
        "failed": sum(e["status"] == "failed" for e in sample),
        "passing_seconds": round(
            sum(duration(e) for e in sample if e["status"] == "passed") / 1000, 3
        ),
        "seconds": [
            round(x / 1000, 3) for x in (duration(end), duration(stop), cart, menu, ceiling)
        ],
        "percent": round(100 * ceiling / duration(end), 2),
    }


def controls(events):
    first = next(e for e in events if e["kind"] == "test.start" and e.get("case_id") in TRIAL)
    for broken in (
        [e for e in events if e["kind"] != "assertion" or e.get("case_id") != REPORT],
        [first, *events],
        [
            {**e, "variant_id": "extra"}
            if e["kind"] == "assertion" and e.get("case_id") == REPORT
            else e
            for e in events
        ],
    ):
        try:
            measure(broken)
        except ValueError:
            continue
        raise AssertionError("inconsistent evidence")
    sample = [e for e in events if e["kind"] == "test.end" and e["case_id"] in TRIAL]
    a, b = sample[:2]
    for key, value in (
        ("case_id", b["case_id"]),
        ("variant_id", "extra"),
        ("attempt_id", "other"),
        ("duration_ms", -1),
        ("duration_ms", float("nan")),
        ("status", "skipped"),
        ("seq", 0),
        ("worker", "other"),
    ):
        try:
            measure([{**e, key: value} if e is a else e for e in events])
        except ValueError:
            continue
        raise AssertionError(key)


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        data = [
            json.loads(line)
            for line in (Path(directory) / "run.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        summary = measure(data)
        controls(data)
        print(Path(directory).name, summary)
