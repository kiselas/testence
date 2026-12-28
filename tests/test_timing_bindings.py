"""An unchanged node ID must not hide a different variant or assertion contract."""

import json
from copy import deepcopy

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_bindings import binding_digest
from testence.timing_workload import (
    ShardSummary,
    comparison,
    describe,
    describe_shards,
    render_comparison,
)
from tests.test_timing_workload import write_run


@pytest.fixture
def saved(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "same"))
    events = reconcile_events(raw)
    collection = next(e for e in raw if e["kind"] == "collection.end")
    cases = []
    for e in events:
        if e["kind"] in {"test.start", "test.end"}:
            e["parameters"] = {"mode": "private-" + e["variant_id"]}
            e["assertions"] = deepcopy(e["assertions"])
            e["assertions"][0]["expected"] = {"enabled": True, "count": 1}
        if e["kind"] == "test.start":
            cases.append(deepcopy(e))
    collection["cases"] = cases
    assert not describe(raw, events)["issues"]
    return raw, events, cases


def compare(left, right):
    report = comparison({"workload": left, "wall_ms": 1000}, {"workload": right, "wall_ms": 100})
    assert "private-" not in json.dumps(report)
    assert "private-" not in str(render_comparison(report))
    return report


def reject(work, issue):
    assert issue in work["issues"]
    assert compare(work, work)["wall_change_pct"] is None


@pytest.mark.parametrize(
    "field",
    [
        "project_id",
        "case_id",
        "variant_id",
        "parameters",
        "claims",
        "assertions",
        "plan_digest",
        "policy_digest",
    ],
)
@pytest.mark.parametrize("where", ["collection", "start", "end"])
def test_missing_field_at_one_boundary_blocks_even_self_comparison(saved, field, where):
    raw, events, cases = saved
    if where == "collection":
        row = cases[0]
    else:
        row = next(e for e in events if e["kind"] == "test." + where)
    del row[field]
    result = describe(raw, events)
    issue = "attempt_binding_mismatch" if where == "end" else "collection_binding_mismatch"
    reject(result, issue)


@pytest.mark.parametrize("key", ["parameters", "variant_id"])
def test_swapped_declarations_cannot_follow_the_same_names(saved, key):
    raw, events, (a, b) = saved
    a[key], b[key] = b[key], a[key]
    reject(describe(raw, events), "collection_binding_mismatch")


@pytest.mark.parametrize("value", [1, 1.0, False, None, "private-true", [True]])
def test_nested_expected_change_on_all_boundaries_still_changes_workload(saved, value):
    raw, events, cases = saved
    before = describe(raw, events)
    for row in [
        cases[0],
        *(
            e
            for e in events
            if e["kind"] in {"test.start", "test.end"} and e["nodeid"] == cases[0]["nodeid"]
        ),
    ]:
        row["assertions"][0]["expected"]["enabled"] = value
    after = describe(raw, events)
    assert not after["issues"]
    result = compare(before, after)
    assert result["differences"] == ["bindings"] and result["wall_change_pct"] is None


@pytest.mark.parametrize("defect", ["changed", "omitted", "partial"])
def test_other_worker_cannot_override_a_snapshot(saved, defect):
    raw, events, cases = saved
    shards = ShardSummary()
    for e in raw:
        shards.observe(e)
    selected = next(e for e in raw if e["kind"] == "collection.end")
    good = describe_shards(shards, events)
    if defect == "changed":
        cases[1]["assertions"][0]["expected"]["count"] = 1.0
    elif defect == "omitted":
        del selected["cases"]
    else:
        cases[0] = {"nodeid": cases[0]["nodeid"]}
    assert describe_shards(shards, events) == good
    shards.observe(dict(selected, worker="gw1"))
    assert "collection_binding_mismatch" in shards.issues
    if defect == "partial":
        assert "invalid_collection_bindings" in shards.issues


@pytest.mark.parametrize("names", [True, False])
def test_direct_writer_compatibility_and_detectable_pytest_loss(saved, names):
    raw, events, cases = saved
    inventory = next(e for e in raw if e["kind"] == "collection.end")
    full = describe(raw, events)
    if names:
        inventory["cases"] = [{"nodeid": e["nodeid"]} for e in cases]
    else:
        del inventory["cases"]
    direct = describe(raw, events)
    assert not direct["issues"] and compare(direct, direct)["wall_change_pct"] == -90
    assert compare(full, direct)["differences"] == ["bindings"]
    first = next(e for e in events if e["kind"] == "test.start")
    first.update(file="example.py", code="test_save")
    reject(describe(raw, events), "missing_collection_bindings")


@pytest.mark.parametrize("size", [1, 63, 64, 65, 128, 129])
def test_worker_order_and_mapping_order_do_not_change_batched_digest(size):
    rows = [dict(nodeid=f"test[{i}]", parameters={"a": i, "b": False}) for i in range(size)]
    reversed_rows = [
        dict(row, parameters=dict(reversed(row["parameters"].items()))) for row in reversed(rows)
    ]
    assert binding_digest(rows) == binding_digest(reversed_rows)
    reversed_rows[0]["parameters"]["b"] = 0
    assert binding_digest(rows) != binding_digest(reversed_rows)


@pytest.mark.parametrize("bad", [float("inf"), float("nan")])
def test_invalid_nested_number_is_never_an_equal_contract(saved, bad):
    raw, events, cases = saved
    cases[0]["assertions"][0]["expected"]["count"] = bad
    reject(describe(raw, events), "invalid_collection_bindings")
    next(e for e in events if e["kind"] == "test.start")["parameters"]["mode"] = bad
    reject(describe(raw, events), "invalid_attempt_binding")


def test_legacy_summary_without_declaration_digest_is_not_comparable(saved):
    raw, events, _ = saved
    old = describe(raw, events)
    del old["bindings"]
    report = compare(old, old)
    assert report["differences"] == ["bindings"] and report["wall_change_pct"] is None
