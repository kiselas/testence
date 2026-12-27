"""Collection metadata must be verifiable before a faster run earns a percentage."""

from copy import deepcopy
from typing import Any

import pytest

from testence import metrics, timing
from testence.evidence.reconcile import reconcile_events
from testence.timing_workload import comparison, describe
from tests.test_timing_workload import write_run


@pytest.fixture
def single(tmp_path):
    path = write_run(tmp_path, "one", count=1)
    return metrics.read_raw_run(path)


@pytest.mark.parametrize(
    ("kind", "field", "value", "code"),
    [
        ("collection.end", "selected", True, "invalid_collection_counts"),
        ("collection.end", "selected", 1.0, "invalid_collection_counts"),
        ("collection.end", "errors", False, "invalid_collection_counts"),
        ("collection.end", "errors", 0.0, "invalid_collection_counts"),
        ("collection.end", "errors", None, "invalid_collection_counts"),
        ("collection.end", "errors", [], "invalid_collection_counts"),
        ("collection.end", "deselected", -1, "invalid_collection_counts"),
        ("collection.end", "nodeids", 7, "invalid_collection_nodeids"),
        ("collection.end", "nodeids", [" "], "invalid_collection_nodeids"),
        ("collection.end", "nodeids", [None], "invalid_collection_nodeids"),
        ("collection.end", "cases", 7, "invalid_collection_cases"),
        ("collection.end", "cases", [{"nodeid": 7}], "invalid_collection_cases"),
        ("run.end", "collection_errors", False, "invalid_run_counts"),
        ("run.end", "deselected", 0.0, "invalid_run_counts"),
        ("run.end", "reruns", False, "invalid_run_counts"),
    ],
)
def test_damaged_inventory_keeps_deltas_but_withholds_speed(
    tmp_path, monkeypatch, single, kind, field, value, code
):
    monkeypatch.setattr(metrics, "read_raw_run", lambda path: deepcopy(single))
    original = timing.load(tmp_path, include_workload=True)
    assert original["workload"]["issues"] == []
    raw = deepcopy(single)
    next(e for e in raw if e["kind"] == "run.end")["duration_ms"] = 100
    next(e for e in raw if e["kind"] == kind)[field] = value
    final = reconcile_events(raw)[-1]
    assert final["run_status"] == "incomplete"
    assert code in {error["code"] for error in final["integrity_errors"]}

    monkeypatch.setattr(metrics, "read_raw_run", lambda path: deepcopy(raw))
    damaged = timing.load(tmp_path, include_workload=True)
    for first, second in ((original, damaged), (damaged, original), (damaged, damaged)):
        doc = timing.compare(first, second)
        assert doc["workload"]["wall_change_pct"] is None
        assert doc["by_test"][0]["delta_ms"] is not None
        assert "withheld" in timing.render(doc)


@pytest.mark.parametrize("kind", ["collection.skip", "collection.error"])
def test_explicit_collection_failure_overrides_clean_counts(single, kind):
    single.insert(1, dict(kind=kind, worker="controller"))
    work = describe(single, reconcile_events(single))
    assert "incomplete_collection" in work["issues"]


@pytest.mark.parametrize("cases", [[], [7], [{}], [{"nodeid": "different"}]])
def test_optional_case_inventory_must_match_if_present(single, cases):
    events = reconcile_events(single)
    inventory = next(e for e in single if e["kind"] == "collection.end")
    inventory["cases"] = [{"nodeid": inventory["nodeids"][0]}]
    assert describe(single, events)["issues"] == []
    inventory["cases"] = cases
    assert "invalid_collection_cases" in describe(single, events)["issues"]


@pytest.mark.parametrize("field", ["exit_code", "collection_errors", "reruns"])
@pytest.mark.parametrize("value", [False, 0.0])
def test_bad_original_end_cannot_be_hidden_by_reconciliation(single, field, value):
    events = reconcile_events(single)
    next(e for e in single if e["kind"] == "run.end")[field] = value
    assert "unsuccessful_run" in describe(single, events)["issues"]


def test_numeric_nodeid_cannot_match_by_string_conversion(single):
    events = reconcile_events(single)
    inventory = next(e for e in single if e["kind"] == "collection.end")
    inventory["nodeids"] = ["7"]
    for row in events:
        if row.get("test"):
            row["nodeid"] = row["test"] = "7"
    good: dict[str, Any] = {"workload": describe(single, events), "wall_ms": 1000}
    assert comparison(good, good)["wall_change_pct"] == 0
    inventory["nodeids"] = [7]
    changed: dict[str, Any] = {"workload": describe(single, events), "wall_ms": 500}
    assert "invalid_collection_nodeids" in changed["workload"]["issues"]
    assert comparison(good, changed)["wall_change_pct"] is None
    inventory["nodeids"] = ["7"]
    next(e for e in events if e["kind"] == "test.end")["nodeid"] = 7
    assert "missing_identity" in describe(single, events)["issues"]
