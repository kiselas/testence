"""Audit actual clicks, persistence failures and attempts across both binaries."""

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from matrix import CHANNELS, HERE, OUTCOMES, check, read

from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.timing import compare
from testence.ui_policy import ui_plan_errors_batch

sys.path[:0] = [str(HERE.parent / folder) for folder in ("ND-LAB-43", "ND-LAB-47")]
from compare_runs import NEW, inspect  # noqa: E402
from worker import probe  # noqa: E402


def review(path, data):
    root = path / "runs" / data["id"]
    events = read_raw_run(root)
    run = LoadedRun.from_events(events, root)
    assert not run.integrity_errors
    plan = load_plan(path / "plan.json")
    assert len(run.tests) == 22 and all(not t.reruns for t in run.tests)
    reasons = {}
    for test in run.tests:
        key = test.nodeid.split("[")[-1][:-1]
        assert test.assurance == OUTCOMES[key]
        failed = key in ("other-write", "lost", "offline")
        assert test.status == ("failed" if failed else "passed")
        assert bool(test.assurance_reasons) == (test.assurance != "verified")
        reasons[key] = sorted(test.assurance_reasons)
    assert reasons["client-repair"] == [
        "unverified persistence a.stored: unexpected test API request between click and fresh read"
    ]
    ci = read(path / "ci.json")
    assert ci["quality"]["mode"] == "assurance" and ci["quality"]["exit_code"] == 10
    first, second = ui_plan_errors_batch(run, [plan, plan])
    assert first == second
    for errors in (first, ci["quality"]["errors"]):
        for key, status in OUTCOMES.items():
            items = [e for e in errors if f"[{key}]" in e and "unverified persistence" in e]
            assert len(items) == int(status == "unverified"), (key, items)
    clicks = defaultdict(list)
    first_tests = {}
    for e in events:
        if e["kind"] == "test.start":
            first_tests.setdefault(e["worker"], e["proof_id"])
        if (e.get("operation") or {}).get("method") != "click":
            continue
        if e["kind"] == "step.start":
            assert e["target"] == "role='button' name='Save'" and not e.get("weakenings")
        else:
            assert e["kind"] == "step.end" and e["status"] == "ok"
            assert e["operation"]["dispatch"] == "returned"
            name = "first" if first_tests[e["worker"]] == e["proof_id"] else "later"
            clicks[name].append(e["duration_ms"])
    assert len(clicks["first"]) == 4 and len(clicks["later"]) == 18
    calls = [
        e for e in events if e["kind"] == "api.request" and e["test"].endswith("[client-repair]")
    ]
    assert [(e["method"], e["status"]) for e in calls] == [
        ("GET", 200),
        ("POST", 201),
        ("GET", 200),
    ]
    assert [calls[i]["response"]["body"]["stored"] for i in (0, 2)] == [False, True]
    return (reasons, sorted(first)), clicks


def analyze(root):
    times = read(root / "times.json")
    assert set(times) == set(CHANNELS) and all(len(v) == 6 and min(v) > 0 for v in times.values())
    baseline = None
    summary = {k: defaultdict(list) for k in CHANNELS}
    checks = []
    for i in range(6):
        timings = []
        for name in CHANNELS:
            path = root / f"p{i}-{name}"
            data = check(path, name)
            stats, timing, work = inspect(path, NEW, mixed=True)
            timings.append(timing)
            details, clicks = review(path, data)
            signature = (
                work,
                details,
                (path / "plan.json").read_bytes(),
                (path / "test_save.py").read_bytes(),
            )
            if baseline is None:
                baseline = signature
            assert signature == baseline, path
            cases, wrong = probe(path)
            assert wrong == 0
            stats["changed_workers"].append(cases)
            stats["reads"].append(sum(data["reads"].values()))
            stats["click.first"] = clicks["first"]
            stats["click.later"] = clicks["later"]
            for key, vals in stats.items():
                summary[name][key].extend(vals)
        doc = compare(*timings)["workload"]
        assert doc["wall_change_pct"] is None
        assert set(doc["differences"]) <= {"polling"}
        for side in ("before", "after"):
            assert set(doc[side]["issues"]) == {
                "assurance_gap",
                "nonpassing_test",
                "unsuccessful_run",
            }
        checks.append(doc)
    print("differences", Counter(tuple(d["differences"]) for d in checks))
    for key in (
        "controller",
        "browser.worker_start",
        "browser.worker_close",
        "setup.first",
        "attempt.first",
        "attempt.rest",
        "click.first",
        "click.later",
        "reads",
        "changed_workers",
    ):
        for channel in CHANNELS:
            vals = summary[channel][key]
            print(
                key,
                channel,
                "n / sum / median / max / >=300",
                len(vals),
                round(sum(vals), 3),
                round(statistics.median(vals), 3),
                max(vals),
                sum(v >= 300 for v in vals),
            )
    full, shell = times["full"], times["shell"]
    delta = [a - b for a, b in zip(full, shell, strict=True)]
    print(
        "process",
        statistics.median(full),
        statistics.median(shell),
        "paired",
        statistics.median(delta),
        "wins",
        sum(d > 0 for d in delta),
    )
    (root / "summary.json").write_text(
        json.dumps(dict(metrics=summary, workloads=checks, reasons=baseline[1]), indent=2)
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]))
