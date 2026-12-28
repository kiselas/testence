"""Equal engine counts can hide different failed calls on individual variants."""

import json
from copy import deepcopy

import pytest

from testence import metrics, timing
from testence.evidence.reconcile import reconcile_events
from testence.timing_waits import WaitOutcomes
from testence.timing_workload import describe
from tests.test_timing_selection import compare
from tests.test_timing_workload import write_run


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    path = write_run(tmp_path_factory.mktemp("outcomes"), "outcomes", waits=[{"click": 2}] * 2)
    raw = metrics.read_raw_run(path)
    return raw, reconcile_events(raw)


def sample(n, ms):
    return {"n": n, "ms": ms}


def waits(name="click", failed=0, ms=1):
    parts = {}
    if failed < 2:
        parts["ok"] = sample(2 - failed, (2 - failed) * ms)
    if failed:
        parts["failed"] = sample(failed, failed * ms)
    return dict(ops=2, waited_ms=2 * ms, by_op={name: dict(n=2, ms=2 * ms, outcomes=parts)})


def replace(events, a, b):
    return [
        dict(e, **(a, b)[int(e["variant_id"])]) if e["kind"] == "test.waits" else e for e in events
    ]


def work(saved, a, b):
    raw, events = saved
    return describe(raw, replace(events, a, b))


def different(saved, a, b):
    left = work(saved, a, b)
    right = work(saved, b, a)
    assert not left["issues"] and not right["issues"]
    assert compare(left, left)["wall_change_pct"] == -50
    result = compare(left, right)
    assert result["differences"] == ["operations"] and result["wall_change_pct"] is None
    assert "private-" not in json.dumps(result)


@pytest.mark.parametrize(
    "op",
    [
        "expect_text",
        "click",
        "fill(fast)",
        "select_label",
        "observe_together",
        "expect_table",
        "settle",
        "api.request",
        "private-label",
    ],
)
@pytest.mark.parametrize("failed", [1, 2])
def test_equal_suite_totals_do_not_hide_moved_failures(saved, op, failed):
    different(saved, waits(op), waits(op, failed))


@pytest.mark.parametrize("op", ["expect_table", "observe_together"])
@pytest.mark.parametrize("reason", ["mismatch", "ambiguous", "unknown"])
def test_returned_group_has_a_separate_condition(saved, op, reason):
    a = waits(op)
    b = waits(op)
    a["by_op"][op]["conditions"] = dict(matched=sample(2, 2))
    b["by_op"][op]["conditions"] = {"matched": sample(1, 1), reason: sample(1, 1)}
    different(saved, a, b)


def test_duration_and_order_are_not_operation_identity(saved):
    a, b = waits(failed=1), waits(failed=1, ms=5)
    for record in (a, b):
        record["by_op"].update(waits("private-custom")["by_op"])
        record["ops"] += 2
        record["waited_ms"] += 2
    b["by_op"] = dict(reversed(b["by_op"].items()))
    click = b["by_op"]["click"]
    click["outcomes"] = dict(reversed(click["outcomes"].items()))
    assert compare(work(saved, a, b), work(saved, b, a))["wall_change_pct"] == -50


def test_private_names_remain_distinct_and_never_appear(saved):
    different(saved, waits("private-a"), waits("private-b"))


def test_no_outcome_partition_is_distinct_from_zero_failures(saved):
    a = waits()
    b = waits()
    del b["by_op"]["click"]["outcomes"]
    legacy = dict(by_op={"click": sample(2, 2)})
    different(saved, a, b)
    different(saved, b, legacy)
    different(saved, legacy, a)


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        [],
        False,
        {"unsupported": sample(2, 2)},
        {"ok": sample(1, 2)},
        {"failed": sample(2, 1)},
        {"ok": sample(1, 1), "failed": sample(1, 2)},
    ],
)
def test_bad_partition_rejects_self_comparison(saved, value):
    a = waits()
    a["by_op"]["click"]["outcomes"] = value
    left = work(saved, a, waits())
    assert "invalid_operations" in left["issues"]
    assert compare(left, left)["wall_change_pct"] is None


@pytest.mark.parametrize("level", ["totals", "group", "part"])
@pytest.mark.parametrize(
    "field,bad",
    [
        ("n", True),
        ("n", 2.0),
        ("n", 3),
        ("n", None),
        ("ms", False),
        ("ms", 1.01),
        ("ms", 3),
        ("ms", None),
        ("ms", float("inf")),
    ],
)
def test_totals_and_times_are_reconciled_at_every_level(saved, level, field, bad):
    a = waits()
    group = a["by_op"]["click"]
    if level == "totals":
        a["ops" if field == "n" else "waited_ms"] = bad
    elif level == "group":
        group[field] = bad
    else:
        group["outcomes"]["ok"][field] = bad
    left = work(saved, a, waits())
    assert "invalid_operations" in left["issues"]
    assert compare(left, left)["wall_change_pct"] is None


@pytest.mark.parametrize("missing", ["ops", "waited_ms", "both", "top"])
def test_damaged_totals_cannot_be_read_as_legacy(saved, missing):
    a = waits()
    if missing == "top":
        del a["by_op"]["click"]["outcomes"]
        a["top"] = []
    if missing != "ops":
        del a["waited_ms"]
    if missing != "waited_ms":
        del a["ops"]
    assert "invalid_operations" in work(saved, a, waits())["issues"]


def test_explicit_unknown_never_gets_a_percentage(saved):
    a = waits()
    a["by_op"]["click"]["outcomes"] = dict(unknown=sample(2, 2))
    left = work(saved, a, a)
    assert "unknown_wait_outcome" in left["issues"]
    assert compare(left, left)["wall_change_pct"] is None


@pytest.mark.parametrize("corrupt", [True, False])
def test_combined_read_reuses_only_current_event_and_preserves_diagnostics(
    saved, monkeypatch, corrupt
):
    a = waits()
    a["by_op"].update(waits("wait_for_response")["by_op"])
    a.update(ops=4, waited_ms=4)
    if corrupt:
        a["by_op"]["click"]["outcomes"]["ok"]["n"] = 1
    rows = replace(saved[0], a, waits(failed=1))
    monkeypatch.setattr(metrics, "read_raw_run", lambda path: deepcopy(rows))
    original = WaitOutcomes.observe
    seen = []

    def record(self, event):
        seen.append(event["variant_id"])
        return original(self, event)

    monkeypatch.setattr(WaitOutcomes, "observe", record)
    single = timing.load("local")
    with_work = timing.load("local", include_workload=True)
    assert seen == ["0", "1"] * 2
    workload = with_work.pop("workload")
    assert with_work == single
    if corrupt:
        assert single["wait_outcomes"] is None
        assert {"invalid_operations", "invalid_network_waits"} <= set(workload["issues"])
    else:
        assert not workload["issues"] and workload["network_waits"] == 2
        assert single["wait_outcomes"]["failed"]["n"] == 1


@pytest.mark.parametrize("first_bad", [True, False])
def test_duplicate_is_never_overwritten_by_the_reused_row(saved, monkeypatch, first_bad):
    rows = replace(saved[0], waits(), waits(failed=1))
    i = next(i for i, e in enumerate(rows) if e["kind"] == "test.waits")
    rows.insert(i + int(not first_bad), dict(rows[i], ops=3))
    monkeypatch.setattr(metrics, "read_raw_run", lambda path: deepcopy(rows))
    single = timing.load("local")
    doc = timing.load("local", include_workload=True)
    assert "duplicate_wait_summary" in doc.pop("workload")["issues"]
    assert doc == single and doc["wait_outcomes"] is None
