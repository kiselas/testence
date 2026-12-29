"""A failed UI assertion must exercise the same check in both ledgers."""

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

import pytest

from testence import controls
from testence.assurance import POLICY_DIGEST
from testence.evidence.writer import EvidenceWriter
from testence.export import LoadedRun
from testence.together import expected_ui, observed_ui
from tests.test_comparison import DIGEST
from tests.test_negative_oracles import CONTROL, pair, proof

UI = {"result": "ui"}


def check_pair(green, negative, same):
    claim, binding = proof(green, negative)
    assert claim["outcome"] == binding["outcome"] == ("proven" if same else "stale")
    assert binding["failed_assertion_ids"] == (["result"] if same else [])
    if not same:
        assert "bound check" in claim["evidence"][0]["reason"]


def changed(
    run,
    *,
    method="expect_text",
    target="message",
    engine="synthetic",
    step="visible",
    context="owner",
    **options,
):
    events = deepcopy(run.events)
    for event in events:
        kind = event["kind"]
        if kind in ("step.start", "step.end"):
            event["step"] = step
            event["operation"].update(
                method=method,
                engine_type=engine,
                browser_context=context,
                producer=f"testence.dsl.steps.Actions.{method}",
            )
            if kind == "step.start":
                event["target"] = target
            elif method == "expect_screenshot":
                event["operation"]["dispatch"] = "returned"
        elif kind == "assertion" and event["assertion_id"] == "result":
            event["step"] = step
            event["expected"] = dict(target=target, **options)
            if event["outcome"] == "passed":
                event["actual"]["target"] = target
                if options.get("unique"):
                    event["actual"]["unique"] = True
                if method == "expect_value":
                    event["actual"]["visible"] = True
                if method == "expect_table":
                    event["actual"] = event["expected"].copy()
            if method == "expect_screenshot":
                visual(event, **options)
        if method == "expect_table" and event.get("assertions"):
            event["assertions"][0]["table"] = dict(target=target, **options)
    return LoadedRun.from_events(events)


@pytest.mark.parametrize("workers", [False, True])
@pytest.mark.parametrize(
    "change",
    [
        {"method": "expect_visible", "visible": True},
        {"method": "expect_enabled", "enabled": True},
        {"method": "expect_disabled", "enabled": False},
        {"target": "private-target"},
        {"engine": "private-engine"},
        {"text": "private-seed", "exact": True},
    ],
)
def test_same_oracle_different_operation(tmp_path, workers, change):
    green, negative = pair(tmp_path, UI, UI, workers=workers)
    check_pair(green, changed(negative, **change), False)


@pytest.mark.parametrize("marker", ["<redacted>", "<truncated:1024>"])
def test_hidden_target_is_not_a_stable_address(tmp_path, marker):
    green, negative = pair(tmp_path, UI, UI)
    address = f"css='.message' within=(testid='{marker}')"
    check_pair(changed(green, target=address), changed(negative, target=address), False)


@pytest.mark.parametrize(
    "options", [dict(exact=True, unique=True), dict(exact=True), dict(exact=False, unique=True)]
)
def test_different_seed_and_runtime_labels_but_same_matching_rules(tmp_path, options):
    green, negative = pair(tmp_path, UI, UI)
    check_pair(
        changed(green, text="private-a", exact=True, unique=True),
        changed(negative, text="private-b", step="another", context="other", **options),
        options == dict(exact=True, unique=True),
    )


@pytest.mark.parametrize("pinned", [True, False])
def test_value_source(tmp_path, pinned):
    green, negative = pair(tmp_path, UI, UI)
    options = dict(method="expect_value", exact=True, visible=True)
    check_pair(
        changed(green, value_from_plan=True, **options),
        changed(negative, value_from_plan=pinned, **options),
        pinned,
    )


@pytest.mark.parametrize("delta", [{}, {"row_count": 2}, {"table_digest": "sha256:" + "b" * 64}])
def test_table_contract(tmp_path, delta):
    green, negative = pair(tmp_path, UI, UI)
    options = dict(method="expect_table", row_count=1, table_digest=DIGEST)
    check_pair(changed(green, **options), changed(negative, **{**options, **delta}), not delta)


def visual(event, *, digest=DIGEST, width=4, height=3, tolerance=0, limit=0):
    failed = event["outcome"] == "failed"
    event["expected"] = {"baseline_digest": digest}
    event["actual"] = dict(
        schema="testence/visual-comparison/1",
        baseline_digest=digest,
        outcome=event["outcome"],
        profile=dict(width=width, height=height),
        channel_tolerance=tolerance,
        max_changed_pixels=limit,
        total_pixels=width * height,
        changed_pixels=2 if failed else 0,
        changed_bbox=[0, 0, 2, 1] if failed else None,
        artifacts={
            name: dict(path=f"visual-{'a' * 32}-{name}.png", digest="sha256:" + code * 64)
            for name, code in zip(("expected", "actual", "stability", "diff"), "abba", strict=True)
        },
    )


@pytest.mark.parametrize(
    "delta",
    [
        {},
        {"width": 5},
        {"height": 5},
        {"tolerance": 1},
        {"limit": 1},
        {"digest": "sha256:" + "c" * 64},
    ],
)
def test_visual_contract(tmp_path, delta):
    green, negative = pair(tmp_path, UI, UI)
    check_pair(
        changed(green, method="expect_screenshot"),
        changed(negative, method="expect_screenshot", **delta),
        not delta,
    )


def grouped(root, *, failed, change=""):
    group = "other" if change == "group" else "offer"
    row = "testid='reward'"
    fields = [("result", ".state", "Ready"), ("caption", ".title", "Use"), ("code", ".code", "A")]
    if change == "omit":
        fields.pop()
    elif change == "order":
        fields.reverse()
    elif change == "text":
        fields[1] = ("caption", ".title", "private-text")
    elif change in ("target", "hidden"):
        fields[1] = ("caption", "<redacted>" if change == "hidden" else ".private-title", "Use")
    specs: list[Mapping[str, Any]] = []
    for aid, css, text in fields:
        rule = dict(check="expect_text", target=f"css={css!r} within=({row})", together=group)
        specs.append(
            dict(
                id=aid,
                claim_id="save",
                oracle="ui",
                required=True,
                simultaneous=rule,
                expected=text,
            )
        )
    test = "test_save[blue]"
    name = "negative" if failed else "green"
    with EvidenceWriter(root, name, worker="", project_id="shop") as writer:
        writer.emit("run.start", control=CONTROL if failed else None)
        writer.bind_test(
            test,
            identity=dict(
                case_id="save", variant_id="blue", attempt_id="1", proof_id=f"{name}-blue-1"
            ),
            plan={"id": "orders", "digest": DIGEST},
            claims=["save"],
            assertions=specs,
            plan_digest=DIGEST,
            test_digest=DIGEST,
            policy_digest=POLICY_DIGEST,
        )
        writer.emit("test.start", test)
        op = dict(
            method="expect_together",
            together=group,
            engine_type="synthetic",
            browser_context="owner",
            producer="testence.dsl.steps.Actions.expect_together",
        )
        writer.emit(
            "step.start",
            test,
            step="row",
            target=row,
            weakenings=[],
            operation=dict(op, dispatch="not_called"),
        )
        for spec in specs:
            bad = failed and spec["id"] == "result"
            expected = expected_ui(
                group, "expect_text", spec["simultaneous"]["target"], spec["expected"]
            )
            writer.emit(
                "assertion",
                test,
                step="row",
                claim_id="save",
                assertion_id=spec["id"],
                oracle_kind="ui",
                outcome="failed" if bad else "passed",
                expected=expected,
                actual=observed_ui(expected, "mismatch" if bad else None),
                source="private-source",
                diff="private-diff",
            )
        writer.emit(
            "step.end",
            test,
            step="row",
            status="fail" if failed else "ok",
            operation=dict(op, dispatch="returned"),
            children=0,
        )
        status = "failed" if failed else "passed"
        writer.emit("test.end", test, status=status, rerun=False)
        writer.emit("run.end", run_status=status, exit_code=int(failed))
    return LoadedRun.from_directory(writer.run_dir)


@pytest.mark.parametrize("change", ["", "group", "omit", "order", "text", "target", "hidden"])
def test_entire_row_is_bound_even_if_only_one_field_failed(tmp_path, change):
    green = grouped(tmp_path, failed=False, change="hidden" if change == "hidden" else "")
    negative = grouped(tmp_path, failed=True, change=change)
    check_pair(green, negative, not change)


def test_swapped_target_cannot_take_credit_for_an_independent_failure(tmp_path):
    checks = {**UI, "record": "api"}
    green, negative = pair(tmp_path, checks, checks, failed=tuple(checks))
    claim, binding = proof(green, changed(negative, target="private-other"))
    assert claim["outcome"] == binding["outcome"] == "proven"
    assert binding["failed_assertion_ids"] == ["record"]


@pytest.mark.parametrize(
    ("oracle", "fails", "calls"), [("ui", True, 2), ("api", True, 0), ("ui", False, 0)]
)
def test_step_index_built_once_per_attempt_only_for_failed_ui(
    tmp_path, monkeypatch, oracle, fails, calls
):
    checks = {"result": oracle, "second": oracle}
    green, negative = pair(tmp_path, checks, checks, failed=tuple(checks) if fails else ())
    original = controls.ui_steps
    observed = []

    def counted(events):
        observed.append(len(events))
        return original(events)

    monkeypatch.setattr(controls, "ui_steps", counted)
    report = controls.evaluate_negative_proof(green, [negative])
    (binding,) = report["variants"]["bindings"]
    assert binding["outcome"] == ("proven" if fails else "stayed_green")
    assert binding["failed_assertion_ids"] == (sorted(checks) if fails else [])
    assert len(observed) == calls
