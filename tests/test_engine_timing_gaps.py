"""An identical omission on both sides must still withhold the speed percentage."""

from copy import deepcopy
from typing import Any

import pytest

from testence import metrics
from testence.evidence.reconcile import reconcile_events
from testence.timing_workload import describe, render_comparison
from tests.test_timing_selection import compare
from tests.test_timing_workload import write_run

ENGINE = "testence.engine.playwright_cdp.PlaywrightCdpEngine"
SIMPLE = [
    "click",
    "fill",
    "click_with",
    "expect_text",
    "expect_hidden",
    "expect_visible",
    "expect_value",
]
GROUPS = [("expect_together", "observe_together"), ("expect_table", "expect_table")]


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    path = write_run(tmp_path_factory.mktemp("timer-coverage"), "base", waits=[{"click": 2}] * 2)
    raw = metrics.read_raw_run(path)
    return raw, reconcile_events(raw)


def timers(*names, outcome="ok", condition="matched"):
    groups: dict[str, Any] = {}
    for name in names:
        n = names.count(name)
        part = dict(n=n, ms=n)
        group: dict[str, Any] = dict(n=n, ms=n, outcomes={outcome: part})
        if name in ("observe_together", "expect_table") and outcome == "ok" and condition:
            group["conditions"] = {condition: part.copy()}
        groups[name] = group
    return dict(by_op=groups, ops=len(names), waited_ms=len(names))


def build(
    saved, method, summaries, *, by="value", repeats=False, early=False, weak=False, **fields
):
    raw, events = saved
    rows: list[dict[str, Any]] = []
    op = dict(method=method, engine_type=ENGINE, producer=f"testence.dsl.steps.Actions.{method}")
    if method == "select":
        op["by"] = by
    if method == "expect_together":
        op["together"] = "private-row"
    op.update(fields)
    for e in events:
        kind = e["kind"]
        if kind in ("step.start", "step.end") and (repeats or e["step"] == "1"):
            dispatch = "not_called" if kind == "step.start" else "returned"
            e = dict(e, operation=dict(op, dispatch=dispatch))
            if weak and kind == "step.start":
                e["weakenings"] = ["fast-actionability"]
        if kind == "test.waits":
            summary = summaries[int(e["variant_id"])]
            if summary is None:
                continue
            e = dict(e, **summary)
            if early:
                rows.insert(len(rows) - 2, e)
                continue
        rows.append(e)
    return describe(raw, rows)


def expect_gap(work, expected):
    assert work["engine_timing_gaps"] == expected
    assert "unconfirmed_engine_timings" in work["issues"]
    diff = compare(work, work)
    assert diff["differences"] == [] and diff["wall_change_pct"] is None
    text = " ".join(render_comparison(diff))
    assert "private-" not in text
    for name, n in expected.items():
        assert f"{name} x{n}" in text


def aligned(work):
    assert not work["issues"] and "engine_timing_gaps" not in work
    assert compare(work, work)["wall_change_pct"] == -50


@pytest.mark.parametrize("method", SIMPLE)
@pytest.mark.parametrize(
    "fault", ["absent", "failed", "unknown", "early", "different", "legacy", "broken"]
)
def test_no_identical_blind_spot(saved, method, fault):
    good = timers(method)
    aligned(build(saved, method, [good, good]))
    bad = deepcopy(good)
    if fault == "absent":
        bad = None
    elif fault in ("failed", "unknown"):
        bad = timers(method, outcome=fault)
    elif fault == "different":
        bad = timers("private-op")
    elif fault == "legacy":
        bad = {"by_op": {method: {"n": 1, "ms": 1}}}
    elif fault == "broken":
        bad["waited_ms"] = 2
    work = build(saved, method, [bad, good], early=fault == "early")
    expect_gap(work, {method: 2 if fault == "early" else 1})


@pytest.mark.parametrize(
    "by,wanted,other", [("label", "select_label", "select"), ("value", "select", "select_label")]
)
@pytest.mark.parametrize("reverse", [True, False])
def test_neighbor_surplus_and_other_mode_cannot_pay_for_a_missing_selection(
    saved, by, wanted, other, reverse
):
    summaries = [timers(wanted, other), timers(wanted, wanted, wanted)]
    if reverse:
        summaries.reverse()
    work = build(saved, "select", summaries, by=by, repeats=True)
    expect_gap(work, {wanted: 1})
    aligned(
        build(saved, "select", [timers(wanted, wanted, wanted, other)] * 2, by=by, repeats=True)
    )


@pytest.mark.parametrize("method", ["expect_enabled", "expect_disabled"])
@pytest.mark.parametrize("missing", [0, 1, 2])
def test_state_needs_both_visibility_checks_and_its_own_timer(saved, method, missing):
    names = ["expect_visible", method, "is_visible"]
    good = timers(*names)
    aligned(build(saved, method, [good, good]))
    absent = names.pop(missing)
    expect_gap(build(saved, method, [timers(*names), good]), {absent: 1})


@pytest.mark.parametrize("method,timer", GROUPS)
@pytest.mark.parametrize("condition", [None, "unknown", "mismatch", "ambiguous"])
def test_returned_group_needs_matching_condition(saved, method, timer, condition):
    good = timers(timer)
    aligned(build(saved, method, [good, good]))
    expect_gap(build(saved, method, [timers(timer, condition=condition), good]), {timer: 1})


@pytest.mark.parametrize("field", ["producer", "engine_type"])
def test_custom_writer_or_engine_has_no_invented_timer_contract(saved, field):
    aligned(build(saved, "click", [None, None], **{field: "private-adapter"}))


def test_legacy_untyped_writer_keeps_its_own_comparison(saved):
    aligned(describe(*saved))


@pytest.mark.parametrize("method", ["click", "fill"])
def test_fast_action_does_not_invent_a_missing_strict_timer(saved, method):
    work = build(saved, method, [timers(f"{method}(fast)")] * 2, weak=True)
    assert work["issues"] == ["non_strict_step"]
    assert "engine_timing_gaps" not in work
    assert compare(work, work)["wall_change_pct"] is None
