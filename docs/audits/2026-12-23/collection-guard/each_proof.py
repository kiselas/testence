"""Negative-only fixture. Is a bogus assertion on one worker hidden by the other three?"""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

from each import WIDTHS, WORKERS
from live import HOOK, PLAN, SETTINGS, SOURCE, check_observations, expected, run, variant, write

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.export import LoadedRun

# Only these deliberately faulty test copies write invented data. Their
# local HTML has no save handler, so its output cannot become Saved.
BROKEN = """
    fault = os.environ.get("PYTEST_XDIST_WORKER")=="gw3" and width in (300,301)
    broken = fault
"""
NEGATIVE = """
    if fault:
        testence_writer.emit("assertion",test=request.node.nodeid,
            source="test_session_forms.py:LINE_NUMBER",
            claim_id="visible",assertion_id="a.visible",
            oracle_kind="api" if width==300 else "ui",
            expected={"saved":True},actual={"saved":True},outcome="passed")
    else:
        ex.expect_text(message,"Saved",claim_id="visible",assertion_id="a.visible")
"""


def launch(root):
    root.mkdir()
    write(root / "expected.json", expected(WIDTHS))
    write(root / "widths.json", WIDTHS)
    write(root / "plan.json", PLAN)
    write(root / "testence.json", SETTINGS)
    changes = [
        (
            "def test_save(ex,width,testence_control):",
            "def test_save(ex,width,testence_control,testence_writer,request):",
        ),
        (
            '    broken = testence_control is not None and testence_control.name == "drop-save"',
            BROKEN,
        ),
        (
            '    ex.expect_text(message,"Saved",claim_id="visible",assertion_id="a.visible")',
            NEGATIVE,
        ),
    ]
    text = SOURCE
    for old, new in changes:
        assert text.count(old) == 1
        text = text.replace(old, new)
    line = text[: text.index("testence_writer.emit(")].count("\n") + 1
    text = text.replace("LINE_NUMBER", str(line))
    (root / "test_session_forms.py").write_text(text, encoding="utf-8")
    (root / "conftest.py").write_text(HOOK, encoding="utf-8")
    start = perf_counter()
    code, output = run(
        root, "--testence-headless", "--testence-browser-reuse", "--dist", "each", workers=4
    )
    (root / "pytest.log").write_text(output, encoding="utf-8")
    print("launch each negative", code, round(perf_counter() - start, 3), flush=True)
    assert code == 0


def audit(root):
    (path,) = (root / "runs").iterdir()
    view = LoadedRun.from_directory(path)
    print(
        "report", path.name, view.run_status, Counter(t.assurance for t in view.tests), flush=True
    )
    assert view.run_status == "passed" and not view.integrity_errors
    starts = [e for e in view.events if e["kind"] == "test.start"]
    assert {(e["worker"], e["variant_id"]) for e in starts} == {
        (w, variant(i)) for w in WORKERS for i in WIDTHS
    }
    assert len(view.tests) == len(starts) == 48
    assert len({t.nodeid for t in view.tests}) == 1
    bad = {
        e["proof_id"]
        for e in starts
        if e["worker"] == "gw3" and e["variant_id"] in {variant(300), variant(301)}
    }
    assert len(bad) == 2
    assert {t.proof_id for t in view.tests if t.assurance != "verified"} == bad
    assert all(t.status == "passed" for t in view.tests)
    check_observations([e for e in view.events if e.get("proof_id") not in bad], False)
    clicks = Counter(
        e["proof_id"]
        for e in view.events
        if e["kind"] == "step.end"
        and e.get("operation", {}).get("method") == "click"
        and e["status"] == "ok"
    )
    assert clicks == Counter(e["proof_id"] for e in starts)
    faults = [e for e in view.events if e["kind"] == "assertion" and e["proof_id"] in bad]
    assert len(faults) == 2 and {(e["oracle_kind"], e["variant_id"]) for e in faults} == {
        ("api", variant(300)),
        ("ui", variant(301)),
    }
    receipt = evaluate_ci(
        run_dir=path,
        run_id=path.name,
        test_exit=0,
        quality_mode="assurance",
        ui_plan=root / "plan.json",
    )
    write(root / "receipt.json", receipt)
    errors = receipt["quality"]["errors"]
    print(
        "verified",
        len(bad),
        "invalid",
        receipt["final_exit"],
        "quality errors",
        len(errors),
        "indexed variants",
        sum(any(variant(w) in error for error in errors) for w in (300, 301)),
        flush=True,
    )
    assert receipt["final_exit"] == receipt["quality"]["exit_code"] == QUALITY_FAILURE_EXIT
    assert any("unverified proof" in error for error in errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args()
    if not args.read:
        launch(args.out)
    audit(args.out)
