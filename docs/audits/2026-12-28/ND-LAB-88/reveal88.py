"""One unchanged plan and an inert Join. Only a nested Reveal can make it green."""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
sys.path[:0] = [str(HERE.parent / "ND-LAB-87"), str(PROJECT / "src"), str(PROJECT / "bench")]
import persistence_proof as bench  # noqa: E402
import series87 as lab  # noqa: E402

from testence.assurance import evaluate_attempt  # noqa: E402

INJECT = """
from testence.engine import Target

@pytest.fixture(autouse=True)
def reveal(ex, variant, monkeypatch):
    wait = ex.engine.expect_visible
    def nested(target, *args, **kwargs):
        if variant == "reference" and target.value.startswith("#guests li#both:"):
            ex.click(Target("role","button",name="Reveal"))
        return wait(target, *args, **kwargs)
    monkeypatch.setattr(ex.engine, "expect_visible", nested)
"""


def main(out, mode):
    assert mode in ("good", "inert", "nested")
    plan, test = lab.specification(bench)
    original = bench.form_html

    def form(variant):
        page = lab.form(original, "early", 0, variant)
        if variant == "reference" and mode != "good":
            anchor = '<ul id="guests">'
            assert page.count(anchor) == page.count('appendGuest("join",') == 1
            page = page.replace(anchor, '<button id="reveal">Reveal</button>' + anchor)
            page = page.replace('appendGuest("join",', 'appendGuest("reveal",')
        return page

    bench.form_html = form
    if mode == "nested":
        bench.FORM_OBSERVER += INJECT
    try:
        result = bench.run(
            out,
            bench.VALID,
            test=test,
            plan=plan,
            channel=lab.series83.CHANNEL,
            check_integrity=True,
        )
    except AssertionError as error:
        assert mode == "inert" and error.args == (out / "pytest.log",)
    else:
        assert mode != "inert" and result["pytest"] == 0 and result["form_checks"] == 4
    path = out / "runs" / ("fresh-" + out.name)
    events = bench.load_run(path)
    run = bench.scale.LoadedRun.from_events(events, path)
    assert not run.integrity_errors and len(run.tests) == 4
    bench.scale.verify_form_checks(run, 4)
    for case in run.tests:
        assert not case.reruns
        if not case.nodeid.endswith("[reference]"):
            assert case.status == "passed" and case.assurance == "verified"
            continue
        rows = [e for e in events if e.get("proof_id") == case.proof_id]
        (terminal,) = [e for e in rows if e["kind"] == "test.end"]
        assessment = evaluate_attempt(rows, terminal)
        assert assessment["assurance"] == case.assurance
        checks = [e for e in rows if e["kind"] == "assertion"]
        assert [e["assertion_id"] for e in checks] == ["a.visible", "a.stored", "a.first", "a.both"]
        assert all(e["outcome"] == "passed" for e in checks[:-1])
        assert all(e["method"] == "GET" for e in rows if e["kind"] == "api.request")
        assert (checks[-1]["outcome"] == "passed") == (mode != "inert")
        assert checks[-1]["step"] == "s7"
        edges = [e for e in rows if e.get("step") in ("s6", "s7", "s8")]
        for e in edges:
            print(
                e["event_id"],
                e["kind"],
                e["step"],
                e.get("target"),
                e.get("children"),
                e.get("status"),
            )
        assert [e["step"] for e in edges if e["kind"] == "step.end"] == (
            ["s6", "s8", "s7"] if mode == "nested" else ["s6", "s7"]
        )
        assert edges[-1]["children"] == int(mode == "nested")
        quality = json.loads((out / "ci.json").read_bytes())["quality"]
        print(case.status, case.assurance, quality["exit_code"])
        if mode == "good":
            assert case.assurance == "verified" and quality["exit_code"] == 0
        elif mode == "inert":
            assert case.status == "failed" and quality["exit_code"] == 10
        else:
            assert case.status == "passed"
            if sys.argv[3] == "before":
                assert case.assurance == "verified" and quality["exit_code"] == 0
            else:
                assert case.assurance == "unverified" and quality["exit_code"] == 10
                assert "[reference] / a.both" in str(quality)
        return
    raise AssertionError("reference missing")


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
