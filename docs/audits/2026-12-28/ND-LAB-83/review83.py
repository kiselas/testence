"""Audit all variants, real action boundaries, UI and persistence obligations before timing."""

import hashlib
import json
import sys
from pathlib import Path
from statistics import median
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "2026-12-27"
sys.path.insert(0, str(LAB / "ND-LAB-53"))
import contract  # noqa: E402
import persistence_proof as bench  # noqa: E402
import run  # noqa: E402

from testence.export import LoadedRun  # noqa: E402
from testence.timing import load  # noqa: E402
from testence.ui_policy import ui_plan_errors_batch  # noqa: E402


def controls(data):
    notes = [e for e in data.events if "form_integrity" in e]
    one, two, *tail = notes
    for changed in (
        notes[1:],
        [one, one, *tail],
        [one, dict(two, variant_id=one["variant_id"]), *tail],
        [one, dict(two, proof_id=one["proof_id"]), *tail],
        [one, dict(two, form_integrity="changed"), *tail],
        [one, dict(two, form_check_us=False), *tail],
        [one, dict(two, kind="assertion"), *tail],
    ):
        try:
            bench.scale.verify_form_checks(
                SimpleNamespace(tests=data.tests, events=changed), len(notes)
            )
        except RuntimeError as err:
            assert "integrity evidence" in str(err)
        else:
            raise AssertionError("invalid receipt accepted")


def inspect(path, group, checked):
    mixed = group == "all"
    cases = list(bench.OUTCOMES) if mixed else bench.VALID
    result = run.read(path / "result.json")
    assert result["channel"] == "chromium-headless-shell"
    assert result["id"] == "fresh-" + path.name
    assert (result["pytest"], result["quality"]) == ((1, 10) if mixed else (0, 0))
    assert result["results"] == {k: bench.OUTCOMES[k] for k in cases}
    assert sum(result["writes"].values()) == (24 if mixed else 4)
    root = path / "runs" / result["id"]
    events = contract.read_raw_run(root)
    plan = contract.load_plan(path / "plan.json")
    assert run.read(path / "plan.json") == bench.PLAN
    records = [dict(a, required=True) for a in bench.PLAN["assertions"]]
    records[1]["persistence"] = contract.persistence_rules(plan)["a.stored"].declaration()
    approved = contract.encode(records)
    nodes = [f"test_save.py::test_save[{k}]" for k in cases]
    declarations = contract.declarations(events, approved, nodes=nodes)
    data = LoadedRun.from_events(events, root)
    assert not data.integrity_errors and len(data.tests) == len(cases)
    assert all(not t.reruns for t in data.tests)
    if mixed:
        _, timing, work = run.inspect(path, run.NEW, mixed=True)
        details, _ = run.review(path, result)
    else:
        timing = load(root, include_workload=True)
        work = result["writes"]
        assert timing["workload"]["workers"] == timing["workload"]["verified"] == 4
        assert timing["workload"]["confirmed"] == timing["workload"]["required"] == 8
        assert ui_plan_errors_batch(data, [plan, plan]) == [[], []]
        assert all(t.status == "passed" and t.assurance == "verified" for t in data.tests)
        details = None
    notes = [e for e in events if "form_integrity" in e]
    if checked:
        bench.scale.verify_form_checks(data, len(cases))
        assert result["form_checks"] == len(cases)
        assert run.read(path / "forms.json") == {
            v: hashlib.sha256(bench.form_html(v).encode()).hexdigest() for v in cases
        }
        controls(data)
    else:
        assert not notes and "form_checks" not in result and not (path / "forms.json").exists()
    for test in data.tests:
        rows = [e for e in events if e.get("proof_id") == test.proof_id and e.get("test")]
        start, end = [
            e for e in rows if e["kind"] in ("step.start", "step.end") and e.get("step") == "s2"
        ]
        assert start["target"] == "role='button' name='Save'" and start["weakenings"] == []
        assert end["operation"]["method"] == "click" and end["operation"]["dispatch"] == "returned"
        assert end["status"] == "ok" and type(end["children"]) is int and end["children"] == 0
        checks = [e for e in rows if e["kind"] == "assertion"]
        assert {e["assertion_id"] for e in checks} == {"a.visible", "a.stored"} and len(checks) == 2
        if checked:
            (entry,) = [e for e in rows if "form_integrity" in e]
            (closed,) = [e for e in rows if e.get("lifecycle_phase") == "context.close"]
            assert entry["test"] == test.nodeid and entry["worker"] == start["worker"]
            assert max(e["seq"] for e in checks) < entry["seq"] < closed["seq"]
    stamp = (
        declarations,
        details,
        work,
        (path / "test_save.py").read_bytes(),
        (path / "plan.json").read_bytes(),
    )
    return stamp, timing, [e["form_check_us"] / 1000 for e in notes]


def batch(root, group):
    reference = None
    costs = []
    samples = []
    for i in range(4):
        pair = []
        clocks = []
        for arm in ("base", "check"):
            folder = root / group / f"p{i}-{arm}"
            stamp, timing, checks = inspect(folder, group, arm == "check")
            if reference is None:
                reference = stamp
            assert reference == stamp
            costs.extend(checks)
            clocks.append(timing)
            wall = run.read(folder / "external.json")
            timers = run.read(folder / "durations.json")
            timers.update(external=wall, without_preflight=wall - timers.get("preflight", 0))
            pair.append(timers)
        doc = run.compare(*clocks)["workload"]
        assert set(doc["differences"]) <= {"polling"}
        if group == "all":
            assert doc["wall_change_pct"] is None
            for key in ("before", "after"):
                assert set(doc[key]["issues"]) == {
                    "assurance_gap",
                    "nonpassing_test",
                    "unsuccessful_run",
                }
        else:
            assert not doc["before"]["issues"] and not doc["after"]["issues"]
        samples.append(pair)
    print(group, len(costs), "checks median/max ms", round(median(costs), 3), max(costs))
    for key in ("external", "pytest", "preflight", "without_preflight"):
        a = [p[0].get(key, 0) for p in samples]
        b = [p[1][key] for p in samples]
        delta = [y - x for x, y in zip(a, b, strict=True)]
        print(group, key, *[round(x, 4) for x in (median(a), median(b), median(delta), *delta)])
    (root / group / "report.json").write_text(json.dumps(dict(samples=samples, costs=costs)))


if __name__ == "__main__":
    assert __debug__
    for name in ("valid", "all"):
        batch(Path(sys.argv[1]).resolve(), name)
