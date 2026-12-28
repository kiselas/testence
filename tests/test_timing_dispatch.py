"""A wall-time gain requires the same recorded dispatch in every variant."""

import json

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_bindings import OperationCache, operation_signature
from testence.timing_changes import ComparedSteps
from testence.timing_workload import describe
from tests.test_timing_changes import pair, result
from tests.test_timing_selection import compare
from tests.test_timing_workload import write_run


@pytest.fixture
def saved(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "dispatch"))
    return raw, reconcile_events(raw)


def edges(method="click", **fields):
    op = dict(method=method, producer="private-source", engine_type="private-browser", **fields)
    return dict(op, dispatch="not_called"), dict(op, dispatch="returned")


def summary(saved, first, second, *, status="ok"):
    raw, events = saved
    rows = []
    for e in events:
        if e["kind"] in ("step.start", "step.end") and e["step"] == "1":
            end = e["kind"] == "step.end"
            a, b = (first, second)[int(e["variant_id"])]
            e = dict(e, operation=b if end else a)
            if end and e["variant_id"] == "1":
                e["status"] = status
        rows.append(e)
    return describe(raw, rows)


def sample(ops):
    a, b = pair()
    a["operation"], b["operation"] = ops
    index = ComparedSteps()
    index.add(a, b, 25)
    return index


def reject(saved, ops):
    work = summary(saved, edges(), ops)
    assert "invalid_operations" in work["issues"]
    assert compare(work, work)["wall_change_pct"] is None
    index = sample(ops)
    assert result(index, index)["matched"] == 0


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize(
    "field,value",
    [
        ("method", "fill"),
        ("producer", "private-other"),
        ("engine_type", "private-other"),
        ("unknown", "private-extra"),
        ("method", False),
        ("method", []),
        ("engine_type", None),
        ("producer", ""),
        ("dispatch", "raised"),
        ("dispatch", "unrecognized"),
    ],
)
def test_one_changed_boundary_after_valid_same_method(saved, side, field, value):
    ops = edges()
    ops[side][field] = value
    reject(saved, ops)


@pytest.mark.parametrize(
    "field,value",
    [
        ("producer", " "),
        ("engine_type", 0),
        ("method", []),
        ("method", ""),
        ("producer", None),
        ("engine_type", None),
        ("by", "value"),
        ("ticks", 5),
        ("together", "private-cohort"),
        ("dispatch", "not_called"),
        ("dispatch", "returned"),
        ("dispatch", "raised"),
        ("future", "extra"),
    ],
)
def test_matching_damage_is_still_damage(saved, field, value):
    ops = edges()
    for op in ops:
        op[field] = value
    reject(saved, ops)


@pytest.mark.parametrize("ops", [(None, None), ({}, {}), (None, {}), ([], []), ("click", "click")])
def test_empty_or_null_operation_is_not_an_untyped_pair(saved, ops):
    reject(saved, ops)


@pytest.mark.parametrize("field", ["producer", "engine_type", "method"])
def test_swap_between_variants_keeps_counts_but_withholds_wall_time(saved, field):
    a, b = edges(), edges()
    for op in b:
        op[field] = "private-changed"
    left, right = summary(saved, a, b), summary(saved, b, a)
    assert not left["issues"] and not right["issues"]
    assert compare(left, left)["wall_change_pct"] == -50
    doc = compare(left, right)
    assert doc["wall_change_pct"] is None and doc["differences"] == ["operations"]
    assert "private-" not in json.dumps(doc)
    assert result(sample(a), sample(b))["matched"] == 0


def test_legacy_end_only_cannot_mask_lost_start(saved):
    raw, events = saved
    legacy = describe(raw, events)
    assert not legacy["issues"] and compare(legacy, legacy)["wall_change_pct"] == -50
    ops = (
        {"method": "click", "dispatch": "not_called"},
        {"method": "click", "dispatch": "returned"},
    )
    both = summary(saved, ops, ops)
    assert not both["issues"] and compare(legacy, both)["wall_change_pct"] is None
    rows = [dict(e, operation=edges()[1]) if e["kind"] == "step.end" else e for e in events]
    assert "invalid_operations" in describe(raw, rows)["issues"]


@pytest.mark.parametrize("outcome", ["raised", "returned", "not_called"])
def test_recovered_failure_preserves_its_dispatch(saved, outcome):
    a, b = edges(), edges()
    b[1]["dispatch"] = outcome
    before = summary(saved, a, a)
    after = summary(saved, a, b, status="fail")
    assert not after["issues"]
    assert compare(before, after)["wall_change_pct"] is None
    other = edges()
    other[1]["dispatch"] = "raised" if outcome == "returned" else "returned"
    assert compare(after, summary(saved, a, other, status="fail"))["wall_change_pct"] is None


def clock(name, **settings):
    ops = edges("clock_" + name, browser_context="private-context", **settings)
    for op in ops:
        op["producer"] = "testence.dsl.steps.Clock." + name
    return ops


@pytest.mark.parametrize(
    "left,right",
    [
        (clock("run_for", ticks=1), clock("run_for", ticks="1")),
        (clock("fast_forward", ticks=10), clock("fast_forward", ticks=11)),
        (clock("install", preset=True), clock("install", preset=False)),
        (
            edges("expect_together", together="private-row"),
            edges("expect_together", together="private-table"),
        ),
    ],
)
def test_argument_identity_survives_comparison_without_exposing_values(saved, left, right):
    a = summary(saved, left, left)
    b = summary(saved, left, right)
    assert not a["issues"] and not b["issues"]
    doc = compare(a, b)
    assert doc["differences"] == ["operations"] and doc["wall_change_pct"] is None
    assert result(sample(left), sample(left))["matched"] == 1
    assert result(sample(left), sample(right))["matched"] == 0


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize(
    "method,field,good,bad",
    [
        ("install", "preset", True, 1),
        ("run_for", "ticks", 1, True),
        ("fast_forward", "ticks", 0, False),
    ],
)
def test_clock_json_types_checked_on_both_edges(saved, side, method, field, good, bad):
    ops = clock(method, **{field: good})
    ops[side][field] = bad
    reject(saved, ops)


def test_cache_holds_copies_and_never_promotes_a_changed_event():
    cache: OperationCache = {}
    a, b = edges()
    sig = operation_signature(a, b, "ok", cache)
    a["producer"] = "private-other"
    with pytest.raises(ValueError):
        operation_signature(a, b, "ok", cache)
    b["producer"] = "private-other"
    assert operation_signature(a, b, "ok", cache) != sig
    a, b = edges()
    assert operation_signature(a, b, "ok", cache) == sig
    for i in range(90):
        a, b = edges(f"m{i}")
        assert operation_signature(a, b, "ok", cache)[0] == f"m{i}"
    assert len(cache) == 64
