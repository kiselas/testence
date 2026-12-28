"""Cross-check four full Save proofs and both required guest transitions per process."""

import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import median

import series87 as lab

sys.path.insert(0, str(lab.HERE.parent / "ND-LAB-86"))
import contexts86  # noqa: E402
import review83 as old  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def inspect(dest, group, index):
    spec, test = lab.specification(old.bench)
    assert read(dest / "plan.json") == spec
    assert (dest / "test_save.py").read_text(encoding="utf-8") == test.replace(
        "VARIANTS", repr(list(lab.CASES))
    )
    assert read(dest / "forms.json") == {
        name: hashlib.sha256(lab.form(old.bench.form_html, group, index, name).encode()).hexdigest()
        for name in lab.CASES
    }
    contexts86.check(dest)
    path = dest / "runs" / f"fresh-{dest.name}"
    events = old.contract.read_raw_run(path)
    data = old.LoadedRun.from_events(events, path)
    assert (
        not data.integrity_errors and len(data.tests) == 4 and all(not t.reruns for t in data.tests)
    )
    old.bench.scale.verify_form_checks(data, 4)
    plan = old.contract.load_plan(dest / "plan.json")
    records = [dict(a, required=True) for a in spec["assertions"]]
    records[1]["persistence"] = old.contract.persistence_rules(plan)["a.stored"].declaration()
    stamp = old.contract.declarations(
        events,
        old.contract.encode(records),
        nodes=[f"test_save.py::test_save[{k}]" for k in lab.CASES],
        claims=spec["scenarios"][0]["claims"],
    )
    receipt = read(dest / "ci.json")
    assert receipt["quality"]["mode"] == "assurance"
    errors = old.ui_plan_errors_batch(data, [plan])[0]
    negative = group == "fault"
    if negative:
        assert receipt["test"]["exit_code"] == 1 and receipt["quality"]["exit_code"] == 10
        assert errors and not (dest / "result.json").exists()
    else:
        assert not errors, errors[:2]
        assert receipt["test"]["exit_code"] == receipt["quality"]["exit_code"] == 0
        result = read(dest / "result.json")
        assert result["results"] == dict.fromkeys(lab.CASES, "verified")
        assert result["writes"] == dict.fromkeys(lab.CASES, 1)
        assert result["channel"] == lab.series83.CHANNEL and result["form_checks"] == 4
        assert all(t.status == "passed" and t.assurance == "verified" for t in data.tests)
    readings = []
    for case in data.tests:
        variant = case.nodeid.split("[")[-1][:-1]
        rows = [e for e in events if e.get("proof_id") == case.proof_id and e.get("test")]
        checks = [e for e in rows if e["kind"] == "assertion"]
        ends = [e for e in rows if e["kind"] == "step.end"]
        (write,) = [e for e in rows if e["kind"] == "persistence.write"]
        assert write["step"] == "s2" and write["status"] == 201
        assert all(e["method"] == "GET" for e in rows if e["kind"] == "api.request")
        assert all(
            e.get("weakenings") == []
            for e in rows
            if e["kind"] == "step.start" and e.get("operation")
        )
        assert [e.get("operation", {}).get("method") for e in ends[:6]] == [
            None,
            "click",
            "expect_text",
            "click",
            "expect_visible",
            "click",
        ]
        for aid in ("a.visible", "a.stored", "a.first"):
            (entry,) = [e for e in checks if e["assertion_id"] == aid]
            assert entry["outcome"] == "passed"
            if aid == "a.stored":
                assert entry["persistence"]["write_id"] == write["event_id"]
        doc = read(dest / f"checks-{variant}.json")
        observed = doc["marks"]
        if group == "brief":
            assert observed["removed"] >= observed["marks"][-1][3]
        delays, fault = lab.conditions(group, index, variant)
        if negative:
            assert case.status == "failed" and case.assurance != "verified"
            assert any(case.nodeid in message and "a.both" in message for message in errors)
            if fault == "overlay":
                assert len(ends) == 6 and ends[-1]["status"] != "ok" and len(checks) == 3
                assert len(observed["clicks"]) == 1
            else:
                assert len(ends) == 7 and ends[-1]["status"] != "ok"
                assert len(checks) == 4 and checks[-1]["outcome"] != "passed"
                assert len(observed["clicks"]) == 2
            print(dest.name, variant, fault, ends[-1]["event_id"], ends[-1]["step"], case.assurance)
            continue
        assert (
            len(checks) == 4
            and checks[-1]["assertion_id"] == "a.both"
            and checks[-1]["outcome"] == "passed"
        )
        assert len(ends) == 7 and all(e["status"] == "ok" for e in ends)
        assert ends[-1]["operation"]["method"] == "expect_visible"
        assert all(
            e["operation"]["dispatch"] == "returned" and e["children"] == 0 for e in ends[1:]
        )
        low = max(b[0] for b in doc["bounds"])
        high = min(b[1] for b in doc["bounds"])
        assert low <= high
        offset = (low + high) / 2
        for spec, click, mark, measured, delay in zip(
            lab.SPECS, observed["clicks"], observed["marks"], doc["checks"], delays, strict=True
        ):
            state, _, name, _ = spec
            assert click[0] == mark[0] == state and mark[2] > 0 and mark[4] == name
            assert measured["target"] == lab.selector(state, name)
            start, end = [measured[key] / 1e6 - offset for key in ("start", "end")]
            assert click[1] <= mark[1] <= mark[3] and mark[3] <= end + (high - low) / 2
            assert 0 < end - start <= 10010
            readings.append(
                dict(
                    case=variant,
                    state=state,
                    lag=end - mark[3],
                    error=(high - low) / 2,
                    observed=mark[3] - click[1],
                    delay=delay,
                    total=end - click[1],
                    duration=end - start,
                    windows=len(measured["calls"]),
                )
            )
    timing = old.load(path, include_workload=True)
    if not negative:
        work = timing["workload"]
        assert (
            work["workers"] == work["verified"] == 4 and work["required"] == work["confirmed"] == 16
        )
        assert not work["issues"]
    return stamp, timing, dict(samples=readings, wall=read(dest / "external.json") * 1000)


def summary(root, name, group, count):
    reference = None
    samples = []
    for i in range(count):
        pair = []
        timings = []
        for arm in lab.ARMS:
            dest = root / name / f"p{i}-{arm}"
            stamp, timing, data = inspect(dest, group, i)
            if reference is None:
                reference = stamp
            assert stamp == reference
            timings.append(timing)
            pair.append(data)
        comparison = old.run.compare(*timings)["workload"]
        if group != "fault":
            assert set(comparison["differences"]) <= {"polling"}
        else:
            assert comparison["wall_change_pct"] is None
        samples.append(pair)
    if group == "fault":
        return
    print(
        name,
        "max clock radius",
        max(s["error"] for p in samples for arm in p for s in arm["samples"]),
    )
    for label, cases in (("all", lab.CASES), ("short", lab.CASES[:2]), ("large", lab.CASES[2:])):
        a, b = [
            [s for p in samples for s in p[k]["samples"] if s["case"] in cases] for k in range(2)
        ]
        a.sort(key=lambda s: (s["case"], s["state"], s["delay"]))
        b.sort(key=lambda s: (s["case"], s["state"], s["delay"]))
        assert [(s["case"], s["state"], s["delay"]) for s in a] == [
            (s["case"], s["state"], s["delay"]) for s in b
        ]
        for key in ("lag", "total", "duration", "windows"):
            x, y = ([s[key] for s in side] for side in (a, b))
            d = [v - u for u, v in zip(x, y, strict=True)]
            print(
                label,
                key,
                len(d),
                sum(v < 0 for v in d),
                *[
                    round(v, 2)
                    for v in (
                        median(x),
                        median(y),
                        median(d),
                        sorted(x)[math.ceil(len(x) * 0.95) - 1],
                        sorted(y)[math.ceil(len(y) * 0.95) - 1],
                        sum(x),
                        sum(y),
                    )
                ],
            )
    gaps = [b["wall"] - a["wall"] for a, b in samples]
    print("wall", *[round(v, 2) for v in (median(gaps), *gaps)])
    (root / name / "report.json").write_text(json.dumps(samples))


if __name__ == "__main__":
    assert __debug__
    summary(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]))
