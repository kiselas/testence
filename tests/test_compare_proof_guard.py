"""Bound UI operations must remain comparable even when outcomes are unchanged."""

import json

import pytest

from testence.cli import main
from testence.comparison import compare_runs
from testence.evidence import EvidenceWriter
from testence.together import expected_ui, observed_ui
from testence.variant_comparison import compare_all, compare_variants
from tests.test_combined_comparison import bound, cli
from tests.test_visual_observations import receipt


def replay(tmp_path, monkeypatch, name, variants, *, mode=None):
    """Emit synthetic attempts through the ordinary pytest proof bindings and writer."""
    original = EvidenceWriter.emit

    def emit(writer, kind, test=None, **data):
        if not test:
            return original(writer, kind, test, **data)
        variant = test.split("[")[1][:-1]
        change = variants[variant]
        context = f"private-{name}-{variant}"

        def action():
            if change == "missing":
                return
            if change == "api":
                original(writer, "api.request", test, method="POST", url="/private-api")
                return
            method = "fill" if change == "fill" else "click"
            if change.startswith("modified"):
                method = "click_with"
            if change in ("select-value", "select-label"):
                method = "select"
            op = dict(
                method=method,
                producer=f"testence.dsl.steps.Actions.{method}",
                engine_type="synthetic",
                browser_context=context,
            )
            if method == "select":
                op["by"] = change.split("-")[1]
            target = (
                "private-wrong" if change in {"target", "modified-target"} else "private-button"
            )
            step = f"private-input-{name}"
            original(
                writer,
                "step.start",
                test,
                step=step,
                target=target,
                operation={**op, "dispatch": "not_called"},
            )
            if change == "orphan":
                return
            original(
                writer,
                "step.end",
                test,
                step="private-foreign" if change == "foreign" else step,
                status="ok",
                operation={**op, "dispatch": "not_called" if change == "dispatch" else "returned"},
                **({"weakenings": ["fast-actionability"]} if change == "weak-end" else {}),
            )

        if kind == "step.start" and change not in ("late", "during"):
            action()
            if change == "repeated":
                action()
        if data.get("step") == "visible":
            data["step"] = f"private-visible-{name}"
            if change.startswith("shot"):
                if kind == "step.start":
                    data["target"] = None
                if kind == "assertion":
                    pin = "sha256:" + ("a" if change == "shot-changed" else "b") * 64
                    data["expected"] = {"baseline_digest": pin}
                    data["actual"] = receipt(pin=pin)
            if change == "message":
                if kind == "step.start":
                    data["target"] = "private-result"
                if kind == "assertion":
                    data["expected"] = {"target": "private-result"}
                    data["actual"] = {"target": "private-result", "matched": True}
            if change == "visible" and kind == "assertion":
                data["actual"] = {"target": "message", "visible": True}
            if change == "contradiction" and kind == "assertion":
                data["actual"]["matched"] = False
            if "operation" in data:
                op = data["operation"]
                op["browser_context"] = context + (
                    "-other" if change in {"context", "shot-context"} else ""
                )
                if change.startswith("shot"):
                    op["method"] = "expect_screenshot"
                    op["producer"] = "testence.dsl.steps.Actions.expect_screenshot"
                if change == "visible":
                    op["method"] = "expect_visible"
                    op["producer"] = "testence.dsl.steps.Actions.expect_visible"
        result = original(writer, kind, test, **data)
        if kind == "step.end" and change == "late":
            action()
        if kind == "step.start" and change == "during":
            action()
        return result

    with monkeypatch.context() as context:
        context.setattr(EvidenceWriter, "emit", emit)
        return bound(
            tmp_path,
            name,
            [(v, dict(failed=() if v == "green" else ("keyboard",))) for v in variants],
            mode=mode,
        )


def test_same_red_variant_records_closing_weakening(tmp_path, monkeypatch):
    before = replay(tmp_path, monkeypatch, "strict", {"red": "normal"})
    after = replay(tmp_path, monkeypatch, "weakened", {"red": "weak-end"})
    assert compare_runs(before, after)["counts"] == {"ui_actions_changed": 1}


@pytest.mark.parametrize("mode", [None, "load"])
@pytest.mark.parametrize("variant", ["green", "red"])
@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing", "ui_actions_changed"),
        ("api", "ui_actions_changed"),
        ("target", "ui_actions_changed"),
        ("fill", "ui_actions_changed"),
        ("late", "ui_action_position_changed"),
        ("visible", "ui_check_changed"),
        ("context", "ui_check_changed"),
    ],
)
def test_changed_ui_evidence(tmp_path, monkeypatch, capsys, mode, variant, change, reason):
    cases = {"red": "normal", "green": "normal"}
    a = replay(tmp_path, monkeypatch, "before", cases)
    b = replay(tmp_path, monkeypatch, "after", {**cases, variant: change}, mode=mode)
    assert compare_variants(a, b)["preserved"]
    for first, second in ((a, b), (b, a)):
        args = cli(first, second)
        assert main(args + ["--json"]) == 1
        output = capsys.readouterr().out
        assert "private" not in output
        report = json.loads(output)
        assert report["changed"] and not report["variants"]["changes"]
        assert report["assertions"] == compare_runs(first, second)
        assert report["assertions"]["counts"] == {reason: 1}
        (row,) = report["assertions"]["changes"]
        assert row["variant_id"] == variant and row["before"] == row["after"]
        if reason != "ui_actions_changed":
            (check,) = row["assertions"]
            assert (check["claim_id"], check["assertion_id"]) == ("save", "screen")
        assert main(args) == 1
        output = capsys.readouterr().out
        assert reason in output and "private" not in output


@pytest.mark.parametrize("mode", [None, "load"])
@pytest.mark.parametrize("damaged", ["red", "green"])
def test_one_corrupt_ui_result_cannot_be_hidden_by_another_variant(
    tmp_path, monkeypatch, capsys, mode, damaged
):
    from testence.export import LoadedRun

    cases = {"red": "normal", "green": "normal"}
    clean = replay(tmp_path, monkeypatch, "before", cases, mode=mode)
    mixed = replay(tmp_path, monkeypatch, "after", {**cases, damaged: "contradiction"}, mode=mode)
    variants = {test.variant_id: test for test in LoadedRun.from_directory(mixed).tests}
    for key, status, assurance in (("red", "failed", "violated"), ("green", "passed", "verified")):
        assert variants[key].status == status
        assert variants[key].assurance == ("unverified" if key == damaged else assurance)
    for first, second, side in ((clean, mixed, "current"), (mixed, clean, "baseline")):
        assert main(cli(first, second) + ["--json"]) == 2
        out, err = capsys.readouterr()
        assert not out and side in err and "private" not in err


def test_new_step_and_context_ids_and_worker_assignment_are_local(tmp_path, monkeypatch):
    cases = {"green": "normal", "red": "normal"}
    a = replay(tmp_path, monkeypatch, "before", cases)
    b = replay(tmp_path, monkeypatch, "after", dict(reversed(cases.items())), mode="load")
    assert not compare_all(a, b)["changed"]


@pytest.mark.parametrize("change", ["orphan", "foreign"])
def test_incomplete_action_refuses_both_sides(tmp_path, monkeypatch, capsys, change):
    a = replay(tmp_path, monkeypatch, "before", {"green": "normal"})
    b = replay(tmp_path, monkeypatch, "after", {"green": change})
    for first, second, side in ((a, b, "current"), (b, a, "baseline")):
        assert main(cli(first, second) + ["--json"]) == 2
        out, err = capsys.readouterr()
        assert not out and side in err and "private" not in err


@pytest.mark.parametrize("boundary", ["step.start", "step.end"])
@pytest.mark.parametrize(
    "field", ["test", "proof_id", "attempt_id", "test_digest", "worker", "case_id", "variant_id"]
)
def test_ui_action_must_belong_to_attempt(tmp_path, monkeypatch, boundary, field):
    from testence.comparison import ComparisonError, _snapshot
    from testence.metrics import load_run

    root = replay(tmp_path, monkeypatch, "before", {"green": "normal"})
    events = load_run(root)
    _snapshot(events)
    (action,) = [
        row
        for row in events
        if row["kind"] == boundary and (row.get("operation") or {}).get("method") == "click"
    ]
    action[field] = "private-foreign"
    with pytest.raises(ComparisonError) as refusal:
        _snapshot(events)
    assert "private" not in str(refusal.value)


@pytest.mark.parametrize(
    "start,change,reason",
    [
        ("normal", "dispatch", "ui_actions_changed"),
        ("normal", "repeated", "ui_actions_changed"),
        ("normal", "late", "ui_action_position_changed"),
        ("select-label", "select-value", "ui_actions_changed"),
        ("normal", "modified", "ui_actions_changed"),
        ("modified", "modified-target", "ui_actions_changed"),
        ("modified", "missing", "ui_actions_changed"),
        ("normal", "message", "expected_changed"),
        ("shot", "shot-changed", "expected_changed"),
        ("shot", "shot-context", "ui_check_changed"),
    ],
)
def test_action_shape_and_position(tmp_path, monkeypatch, start, change, reason):
    a = replay(tmp_path, monkeypatch, "before", {"green": start})
    b = replay(tmp_path, monkeypatch, "after", {"green": change})
    report = compare_all(a, b)
    assert report["changed"] and report["assertions"]["counts"] == {reason: 1}
    assert "private" not in json.dumps(report)


def test_action_inside_a_check_rejects_the_whole_comparison(tmp_path, monkeypatch):
    from testence.comparison import ComparisonError
    from testence.metrics import load_run

    before = replay(tmp_path, monkeypatch, "before", {"green": "normal"})
    after = replay(tmp_path, monkeypatch, "after", {"green": "during"})
    (end,) = [e for e in load_run(after) if e["kind"] == "test.end"]
    assert end["assurance"] == "unverified"
    assert any("nested step inside UI check" in s for s in end["assurance_reasons"])
    with pytest.raises(ComparisonError, match="requires verified passes"):
        compare_all(before, after)


def grouped(tmp_path, monkeypatch, name, *, move=False):
    """Keep both observations bound to one row, changing only one field locator."""
    row = "css='.private-row'"
    fields = {}
    for label in ("screen", "badge"):
        css = "private-alt" if move and label == "badge" else "private-" + label
        fields[label] = dict(
            together="private-pair", check="expect_text", target=f"css='.{css}' within=({row})"
        )
    bind = EvidenceWriter.bind_test
    send = EvidenceWriter.emit

    def declare(writer, test, **kwargs):
        declarations = kwargs["assertions"]
        screen = next(a for a in declarations if a["id"] == "screen")
        declarations.append({**screen, "id": "badge"})
        for item in declarations:
            if item["id"] in fields:
                item.update(simultaneous=fields[item["id"]], expected="private-value")
        return bind(writer, test, **kwargs)

    def emit(writer, kind, test=None, **kwargs):
        if kwargs.get("step") == "visible":
            if kind == "assertion":
                for aid, rule in fields.items():
                    expected = expected_ui(
                        rule["together"], rule["check"], rule["target"], "private-value"
                    )
                    kwargs.update(
                        assertion_id=aid, expected=expected, actual=observed_ui(expected, None)
                    )
                    send(writer, kind, test, **kwargs)
                return
            if kind == "step.start":
                kwargs["target"] = row
            else:
                kwargs["children"] = 0
            kwargs["operation"].update(
                method="expect_together",
                producer="testence.dsl.steps.Actions.expect_together",
                together="private-pair",
                browser_context="private-" + name,
            )
        return send(writer, kind, test, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(EvidenceWriter, "bind_test", declare)
        context.setattr(EvidenceWriter, "emit", emit)
        return bound(tmp_path, name, [("green", dict(failed=()))])


def test_together_detects_one_retargeted_field(tmp_path, monkeypatch):
    a = grouped(tmp_path, monkeypatch, "before")
    b = grouped(tmp_path, monkeypatch, "after")
    assert not compare_all(a, b)["changed"]
    c = grouped(tmp_path, monkeypatch, "changed", move=True)
    report = compare_all(a, c)
    assert report["changed"] and report["assertions"]["counts"] == {"expected_changed": 1}
    (row,) = report["assertions"]["changes"]
    (field,) = row["assertions"]
    assert field["assertion_id"] == "badge" and "private" not in json.dumps(report)
