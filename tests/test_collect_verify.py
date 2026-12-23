"""Only an explicitly selected, recorded mapping mismatch may continue."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from testence.assurance import ui_steps
from testence.contracts import PlanSpec
from testence.debug import debug
from testence.dsl.steps import Actions, SoftAssertionsFailed, StepFailed
from testence.engine import Target
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.oracle import OracleFailed, OracleInconclusive, verify


def document():
    return {
        "schema": "testence/planspec/2",
        "id": "layout",
        "project_id": "audit",
        "title": "Check measurements",
        "scenarios": [{"id": "one", "title": "Layout", "claims": ["size"]}],
        "claims": [dict(id="size", statement="All dimensions match", oracles=["custom", "api"])],
        "assertions": [
            dict(id=k, claim_id="size", oracle=kind, expected="44")
            for k, kind in (("left", "custom"), ("right", "api"), ("bottom", "custom"))
        ],
    }


def setup_actions(engine=None):
    events = []
    writer = SimpleNamespace(emit=lambda kind, **data: events.append(dict(kind=kind, **data)))
    return Actions(
        engine or object(), writer, "layout", plan=PlanSpec.from_dict(document())
    ), events


def compare(ex, key, value=44, **kwargs):
    args = dict(
        oracle_kind="api" if key == "right" else "custom", assertion_id=key, claim_id="size"
    )
    ex.verify(key, {"width": 44}, {"width": value}, **(args | kwargs))


def test_interleaved_and_explicit_failures_keep_all_observations():
    ex, events = setup_actions()
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 42, collect=True)
        with ex.step("independent", check=True):
            compare(ex, "right", 43)
        compare(ex, "bottom", 41, collect=True)
    assert isinstance(err.value.cause, SoftAssertionsFailed)
    assert [f.intent for f in err.value.cause.failures] == ["left", "independent", "bottom"]
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["failed"] * 3
    assert [e["status"] for e in events if e["kind"] == "step.end"] == ["fail", "fail"]
    with ex.soft("another group"):
        compare(ex, "left", collect=True)
    assert events[-1]["status"] == "ok"


def test_ordinary_behavior_and_direct_oracle_source():
    ex, events = setup_actions()
    with pytest.raises(OracleFailed):
        verify(
            ex.writer,
            "layout",
            "left",
            {"width": 44},
            {"width": 41},
            assertion_id="left",
            claim_id="size",
        )
    assert "test_collect_verify.py:" in events[-1]["source"]
    with pytest.raises(OracleFailed):
        compare(ex, "left", 42)
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 42)
        pytest.fail("unselected mismatch continued")
    assert isinstance(err.value.cause, OracleFailed)


@pytest.mark.parametrize(
    "opts",
    [
        {"claim_id": None},
        {"claim_id": ""},
        {"assertion_id": " "},
        {"claim_id": "other"},
        {"assertion_id": "unknown"},
        {"assertion_id": "right"},
        {"oracle_kind": "ui"},
        {"oracle_kind": "api"},
        {"oracle_kind": "custom", "assertion_id": None, "claim_id": None},
        {"collect": 1},
        {"collect": "false"},
    ],
)
def test_bad_binding_or_mode_stops_without_recording(opts):
    ex, events = setup_actions()
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 42, **({"collect": True} | opts))
        pytest.fail("bad configuration continued")
    assert isinstance(err.value.cause, ValueError)
    assert [e["kind"] for e in events] == ["step.start", "step.end"]


def test_collect_needs_soft():
    ex, events = setup_actions()
    with pytest.raises(ValueError, match="soft"):
        compare(ex, "left", collect=True)
    assert not events


@pytest.mark.parametrize("check", [True, False])
def test_no_false_success_for_a_wrapping_step(check):
    ex, events = setup_actions()
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        with ex.step("other", check=check):
            compare(ex, "left", 42, collect=True)
        pytest.fail("conflicting ownership continued")
    assert isinstance(err.value.cause.cause, ValueError)
    assert [e["status"] for e in events if e["kind"] == "step.end"] == ["fail", "fail"]


def test_collected_comparison_and_visible_result_fail_independently():
    def mismatch(*args, **kwargs):
        raise AssertionError("different label")

    ex, events = setup_actions(SimpleNamespace(expect_text=mismatch))
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 40, collect=True)
        ex.expect_text(Target("testid", "label"), "Done", intent="label")
        compare(ex, "right", 44, collect=True)
    assert isinstance(err.value.cause, SoftAssertionsFailed)
    assert [f.intent for f in err.value.cause.failures] == ["left", "label"]
    assert [e["outcome"] for e in events if e["kind"] == "assertion"] == ["failed", "passed"]


def test_failing_action_aborts_after_collected_mismatch():
    def offline(*args, **kwargs):
        raise RuntimeError("offline")

    ex, events = setup_actions(SimpleNamespace(click=offline))
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 40, collect=True)
        ex.click(Target("testid", "save"))
        pytest.fail("browser error continued")
    assert isinstance(err.value.cause, StepFailed)
    assert isinstance(err.value.cause.cause, RuntimeError)
    assert [e["assertion_id"] for e in events if e["kind"] == "assertion"] == ["left"]


@pytest.mark.parametrize(
    "error", [AssertionError("read"), RuntimeError("offline"), OracleInconclusive("missing")]
)
def test_read_interruption_wins_even_after_a_mismatch(error):
    ex, events = setup_actions()

    def read():
        raise error

    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 41, collect=True)
        compare(ex, "right", read(), collect=True)
        pytest.fail("collection error continued")
    assert err.value.cause is error
    assert [e["assertion_id"] for e in events if e["kind"] == "assertion"] == ["left"]


@pytest.mark.parametrize("broken", ["oracle", "assertion"])
def test_writer_raising_oracle_failed_is_not_a_completed_mismatch(broken):
    ex, _ = setup_actions()
    emit = ex.writer.emit
    error = OracleFailed("unrelated", [])

    def failing(kind, **data):
        if kind == broken:
            raise error
        emit(kind, **data)

    ex.writer.emit = failing
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        compare(ex, "left", 42, collect=True)
        pytest.fail("writer error continued")
    assert err.value.cause is error


@pytest.mark.parametrize("failure", ["action", "read"])
def test_explicit_step_must_not_swallow_nested_action_or_unavailable_read(failure):
    def offline(*args, **kwargs):
        raise RuntimeError("browser closed")

    ex, events = setup_actions(SimpleNamespace(click=offline))
    with pytest.raises(StepFailed) as err, ex.soft("measure"):
        with ex.step("explicit", check=True):
            if failure == "action":
                ex.click(Target("testid", "save"))
            else:
                raise OracleInconclusive("unavailable")
        pytest.fail("hard error softened")
    assert isinstance(err.value.cause, StepFailed)
    assert isinstance(
        err.value.cause.cause, StepFailed if failure == "action" else OracleInconclusive
    )
    assert not any(e.get("soft") for e in events)


@pytest.mark.parametrize("faults", [[], ["left", "bottom"]])
def test_real_ledger_and_assurance(tmp_path, faults):
    root = tmp_path
    (root / "testence.json").write_text(
        json.dumps({"project_id": "audit", "base_url": "http://127.0.0.1:1"})
    )
    (root / "plan.json").write_text(json.dumps(document()))
    (root / "test_size.py").write_text(f"""import pytest

@pytest.mark.testence(plan="plan.json",case_id="one",claims=["size"])
def test_size(ex):
    with ex.soft("measure"):
        for key in ("left","right","bottom"):
            ex.verify(key, {{"width":44}}, {{"width":42 if key in {faults!r} else 44}},
                      assertion_id=key,claim_id="size",oracle_kind="api" if key=="right" else "custom",
                      collect=True)
""")
    result = debug(root, "test_size.py::test_size")
    assert result["exit_code"] == int(bool(faults)), result["output_tail"]
    events = load_run(Path(result["run_dir"]))
    checks = [e for e in events if e["kind"] == "assertion"]
    assert [e["assertion_id"] for e in checks] == ["left", "right", "bottom"]
    assert [e["assertion_id"] for e in checks if e["outcome"] == "failed"] == faults
    assert [e["oracle_kind"] for e in checks] == ["custom", "api", "custom"]
    assert all(e["claim_id"] == "size" and e["source"].endswith("test_size.py:7") for e in checks)
    assert not ui_steps(events)
    assert LoadedRun.from_events(events).tests[0].assurance == (
        "violated" if faults else "verified"
    )
