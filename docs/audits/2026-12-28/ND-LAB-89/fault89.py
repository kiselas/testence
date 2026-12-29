"""Verify the failing step and all surviving assertions, including the absence of a click."""

import hashlib
import sys
from pathlib import Path

from review89 import lab, old, read


def review(dest):
    assert read(dest / "plan.json") == old.bench.PLAN
    assert (dest / "test_save.py").read_text(encoding="utf-8") == lab.test_source(
        old.bench
    ).replace("VARIANTS", repr(list(lab.CASES)))
    assert read(dest / "forms.json") == {
        v: hashlib.sha256(lab.page(old.bench.form_html, "fault", 0, v).encode()).hexdigest()
        for v in lab.CASES
    }
    receipt = read(dest / "ci.json")
    assert receipt["test"]["exit_code"] == 1 and receipt["quality"]["exit_code"] == 10
    path = dest / "runs" / f"fresh-{dest.name}"
    events = old.contract.read_raw_run(path)
    data = old.LoadedRun.from_events(events, path)
    assert not data.integrity_errors and len(data.tests) == 4
    old.bench.scale.verify_form_checks(data, 4)
    plan = old.contract.load_plan(dest / "plan.json")
    errors = old.ui_plan_errors_batch(data, [plan])[0]
    for case in data.tests:
        name = case.nodeid.split("[")[-1][:-1]
        _, fault = lab.condition("fault", 0, name)
        assert not case.reruns and case.status == "failed" and case.assurance != "verified"
        assert any(case.nodeid in e and "a.visible" in e for e in errors)
        rows = [e for e in events if e.get("proof_id") == case.proof_id and e.get("test")]
        assert not any(e["kind"] == "api.request" for e in rows)
        ends = [e for e in rows if e["kind"] == "step.end"]
        checks = [e for e in rows if e["kind"] == "assertion"]
        last = {"overlay": "s2", "stuck": "s3", "duplicate": "s3", "wrong": "s4"}[fault]
        assert all(e["status"] == "ok" for e in ends[:-1])
        assert ends[-1]["step"] == last and ends[-1]["status"] == "fail"
        if last == "s4":
            (check,) = checks
            assert check["assertion_id"] == "a.visible" and check["outcome"] == "failed"
        else:
            assert not checks
        marks = read(dest / f"sample-{name}.json")["marks"]
        if fault == "overlay":
            assert marks is None
        else:
            assert marks["open"]
        if fault == "stuck":
            assert marks["reason"] == "stuck"
        if fault == "duplicate":
            assert "strict mode violation" in str(ends[-1])
        print(dest.name, name, last, ends[-1]["event_id"], case.assurance)


if __name__ == "__main__":
    assert __debug__
    for arm in lab.ARMS:
        review(Path(sys.argv[1]) / "fault" / f"p0-{arm}")
