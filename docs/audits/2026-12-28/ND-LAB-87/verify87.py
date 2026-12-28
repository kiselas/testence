"""Audit damaged and real UI checks against the same reviewed plan."""

import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

import review87 as audit
from review87 import lab, old, read

from testence.assurance import evaluate_attempt


def inspect_api(dest):
    audit.contexts86.check(dest)
    path = dest / "runs" / f"fresh-{dest.name}"
    events = old.contract.read_raw_run(path)
    data = old.LoadedRun.from_events(events, path)
    old.bench.scale.verify_form_checks(data, 4)
    plan = old.contract.load_plan(dest / "plan.json")
    assert read(dest / "plan.json") == lab.specification(old.bench)[0]
    assert (
        not data.integrity_errors
        and len(data.tests) == 4
        and all(t.status == "passed" for t in data.tests)
    )
    receipt = read(dest / "ci.json")
    assert receipt["test"]["exit_code"] == 0 and receipt["quality"]["exit_code"] == 10
    for reasons in (receipt["quality"]["errors"], old.ui_plan_errors_batch(data, [plan])[0]):
        assert any(
            "[reference] / a.both" in message and "unexpected test API request" in message
            for message in reasons
        ), reasons
    posts = [e for e in events if e["kind"] == "api.request" and e["method"] == "POST"]
    (post,) = posts
    proof = [e for e in events if e.get("proof_id") == post["proof_id"]]
    (end,) = [e for e in proof if e["kind"] == "step.end" and e["step"] == "s6"]
    (start,) = [e for e in proof if e["kind"] == "step.start" and e["step"] == "s7"]
    assert end["seq"] < post["seq"] < start["seq"]
    print(dest.name, post["event_id"], receipt["quality"]["errors"])


def damage(dest):
    path = dest / "runs" / f"fresh-{dest.name}"
    events = old.contract.read_raw_run(path)
    plan = old.contract.load_plan(dest / "plan.json")
    for mode in (
        "original",
        "missing",
        "false_flag",
        "copied",
        "nested",
        "claimed",
        "bool",
        "weak",
        "skipped",
    ):
        rows = deepcopy(events)
        proof = [e for e in rows if e.get("test", "").endswith("[reference]")]
        start, check, end = [e for e in proof if e.get("step") == "s7"]
        if mode == "missing":
            rows.remove(check)
        elif mode == "false_flag":
            check["actual"]["visible"] = 1
        elif mode == "copied":
            check["actual"] = {"stored": True}
        elif mode == "nested":
            extra = [deepcopy(e) for e in proof if e.get("step") == "s4"]
            for row in extra:
                row["depth"] += 1
                row["step"] = "s8"
                row["event_id"] = "gw0:" + str(row["seq"] + 2000)
                row["seq"] += 2000
            pos = rows.index(check)
            rows[pos:pos] = extra
        elif mode == "claimed":
            end["children"] = 1
        elif mode == "bool":
            end["children"] = False
        elif mode == "weak":
            end["weakenings"] = ["fast-actionability"]
        elif mode == "skipped":
            end["operation"]["dispatch"] = "not_called"
        data = old.LoadedRun.from_events(rows, path)
        attempt = [e for e in rows if e.get("proof_id") == check["proof_id"]]
        (terminal,) = [e for e in attempt if e["kind"] == "test.end"]
        assessment = evaluate_attempt(attempt, terminal)
        errors = old.ui_plan_errors_batch(data, [plan])[0]
        print(mode, assessment["assurance"], errors[:1], data.integrity_errors[:1])
        if mode == "original":
            assert not errors and assessment["assurance"] == "verified"
        elif mode in ("missing", "false_flag", "copied", "skipped"):
            assert errors and assessment["assurance"] != "verified"


def cost(root, name, count):
    for arm in lab.ARMS:
        metrics = []
        for i in range(count):
            dest = root / name / f"p{i}-{arm}"
            for case in lab.CASES:
                rows = read(dest / f"metrics-{case}.json")
                assert len(rows) == 2
                metrics.extend(rows)
        for key in metrics[0]:
            print(
                name,
                arm,
                key,
                len(metrics),
                round(median(r[key] for r in metrics), 2),
                round(sum(r[key] for r in metrics), 2),
            )


if __name__ == "__main__":
    assert __debug__
    root = Path(sys.argv[1])
    if sys.argv[2] == "damage":
        damage(root / "pilot/p0-base")
    if sys.argv[2] == "api":
        for arm in lab.ARMS:
            inspect_api(root / "api" / f"p0-{arm}")
    if sys.argv[2] == "cost":
        cost(root, "cost", 2)
        cost(root, "load", 1)
