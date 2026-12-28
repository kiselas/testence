"""An intentional mismatch still needs its reviewed user action and prior state."""

import json

import pytest

from testence.assurance import POLICY_DIGEST
from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import load_plan
from testence.controls import evaluate_negative_proof
from testence.engine import BUILTIN_ENGINE_TYPES
from testence.evidence.writer import EvidenceWriter
from testence.export import LoadedRun
from tests.test_comparison import DIGEST
from tests.test_ui_select import SLOT, selection_plan

FIELD = SLOT.describe()
BUTTON = "testid='choose'"
CONTROL = dict(name="drop-slot", description="Lose selection", claims=["slot"])


@pytest.fixture
def approved(tmp_path):
    doc = selection_plan()
    doc["x-testence-ui"]["selected"]["actions"].insert(0, dict(method="click", target=BUTTON))
    # A plan may declare the result before its prerequisite.
    doc["assertions"].reverse()
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def record(path, name, change="", *, failed=True):
    plan = load_plan(path)
    test = "test_time"
    specs = [
        dict(id=a.id, claim_id=a.claim_id, oracle="ui", expected=a.expected, required=True)
        for a in plan.assertions
    ]
    if change == "different value":
        next(item for item in specs if item["id"] == "later")["expected"] = "private-value"
    with EvidenceWriter(path.parent / "runs", name, worker="", project_id="audit") as writer:
        writer.emit("run.start", control=CONTROL if failed else None)
        writer.bind_test(
            test,
            identity=dict(
                case_id="time", variant_id="blue", attempt_id="1", proof_id=name + "-time"
            ),
            plan={"id": plan.id, "digest": plan.digest},
            claims=["slot"],
            assertions=tuple(specs),
            plan_digest=plan.digest,
            test_digest=DIGEST,
            policy_digest=POLICY_DIGEST,
        )
        writer.emit("test.start", test)

        def request(method):
            writer.emit("api.request", test, method=method, url="/private-api", status=200)

        def step(sid, method, target, *, aid=None, bad=False, context="owner", **options):
            op = dict(
                method=method,
                browser_context=context,
                engine_type=next(iter(BUILTIN_ENGINE_TYPES)),
                producer=f"testence.dsl.steps.Actions.{method}",
                **options,
            )
            writer.emit(
                "step.start",
                test,
                step=sid,
                target=target,
                weakenings=[],
                operation=dict(op, dispatch="not_called"),
            )
            if aid:
                writer.emit(
                    "assertion",
                    test,
                    step=sid,
                    assertion_id=aid,
                    claim_id="slot",
                    oracle_kind="ui",
                    outcome="failed" if bad else "passed",
                    source="private-source",
                    diff="private-diff",
                    expected=dict(target=target, exact=True, visible=True, value_from_plan=True),
                    actual={"error": "private-error"}
                    if bad
                    else dict(target=target, matched=True, visible=True),
                )
            writer.emit(
                "step.end",
                test,
                step=sid,
                children=0,
                status="fail" if bad else "ok",
                operation=dict(op, dispatch="raised" if bad else "returned"),
            )

        if change == "setup":
            request("POST")
        if change == "early":
            step("s0", "click", BUTTON)
        step(
            "s1",
            "expect_value",
            "private-elsewhere" if change == "anchor" else FIELD,
            aid="ready",
            bad=change == "first failed",
        )
        if change == "reverse":
            step("s2", "select", FIELD, by="label")
        if change == "replace":
            request("POST")
        elif change not in ("omit", "early"):
            step(
                "s3",
                "click",
                "private-button" if change == "target" else BUTTON,
                context="other" if change == "context" else "owner",
            )
        if change in ("write", "read"):
            request("PATCH" if change == "write" else "GET")
        if change != "reverse":
            step("s4", "select", FIELD, by="value" if change == "mode" else "label")
        step("s5", "expect_value", FIELD, aid="selected", bad=change == "middle failed")
        if change != "missing last":
            step("s6", "select", FIELD, by="value")
        if change == "extra":
            step("s7", "click", BUTTON)
        if change == "late write":
            request("DELETE")
        step("s8", "expect_value", FIELD, aid="later", bad=failed)
        if change == "cleanup":
            request("DELETE")
        status = "failed" if failed else "passed"
        writer.emit("test.end", test, status=status, rerun=False)
        writer.emit("run.end", run_status=status, exit_code=int(failed))
    run = LoadedRun.from_directory(writer.run_dir)
    assert not run.integrity_errors
    assert [t.assurance for t in run.tests] == ["violated" if failed else "verified"]
    return run


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize(
    "change",
    [
        "",
        "setup",
        "read",
        "cleanup",
        "early",
        "anchor",
        "reverse",
        "replace",
        "omit",
        "target",
        "context",
        "write",
        "mode",
        "different value",
        "missing last",
        "extra",
        "late write",
    ],
)
def test_negative_control_must_follow_pinned_actions(approved, strict, change):
    green = record(approved, "green", failed=False)
    negative = record(approved, "negative", change)
    receipt = evaluate_ci(
        run_dir=green.run_dir,
        run_id=green.run_id,
        test_exit=0,
        quality_mode="proven",
        ui_plan=approved,
        require_variant_proof=strict,
        negative_runs=[negative.run_dir],
    )
    report = receipt["quality"]["negative_proof"]
    assert "private" not in json.dumps(report)
    claim = report["claims"]["slot"]
    (binding,) = report["variants"]["bindings"]
    valid = change in ("", "setup", "read", "cleanup")
    assert receipt["final_exit"] == (0 if valid else QUALITY_FAILURE_EXIT)
    assert claim["outcome"] == binding["outcome"] == ("proven" if valid else "stale")
    assert binding["failed_assertion_ids"] == (["later"] if valid else [])
    if not valid:
        assert "approved plan and actions" in claim["evidence"][0]["reason"]


@pytest.mark.parametrize(
    ("change", "credited"), [("first failed", "ready"), ("middle failed", "selected")]
)
def test_failed_prerequisite_can_prove_only_its_own_mismatch(approved, change, credited):
    green = record(approved, "green", failed=False)
    negative = record(approved, "negative", change)
    report = evaluate_negative_proof(green, [negative], ui_plan=load_plan(approved))
    (binding,) = report["variants"]["bindings"]
    assert binding["outcome"] == "proven"
    assert binding["failed_assertion_ids"] == [credited]


@pytest.mark.parametrize("bad_first", [True, False])
def test_another_control_cannot_lend_its_prerequisites(approved, bad_first):
    green = record(approved, "green", failed=False)
    bad = record(approved, "bad", "omit")
    good = record(approved, "good")
    runs = [bad, good] if bad_first else [good, bad]
    report = evaluate_negative_proof(green, runs, ui_plan=load_plan(approved))
    assert [e["outcome"] for e in report["claims"]["slot"]["evidence"]] == (
        ["stale", "proven"] if bad_first else ["proven", "stale"]
    )
    assert report["variants"]["bindings"][0]["failed_assertion_ids"] == ["later"]


def test_unpinned_comparison_does_not_infer_actions_from_observed_steps(approved):
    green = record(approved, "green", failed=False)
    negative = record(approved, "negative", "omit")
    report = evaluate_negative_proof(green, [negative])
    assert report["claims"]["slot"]["outcome"] == "proven"
