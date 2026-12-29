"""Private disk reads own their events. Public projections leave the input intact."""

import json
from copy import deepcopy

import pytest

from testence import metrics, timing
from testence.evidence.reconcile import reconcile_events, reconcile_with_ends
from testence.timing_workload import ShardSummary, describe, describe_shards
from tests.test_timing_workload import write_run


@pytest.mark.parametrize(
    ("fault", "issue"),
    [
        ("", None),
        ("missing", "assurance_gap"),
        ("relabeled", "assurance_gap"),
        ("omitted", "collection_mismatch"),
        ("retry", "repeated_attempt"),
        ("truncated", "incomplete_shards"),
    ],
)
def test_owned_read_matches_public_projection_and_retains_failures(
    tmp_path, fault, issue, monkeypatch
):
    from datetime import datetime, timezone

    from testence.evidence import reader

    path = write_run(tmp_path, "owned", fault=fault)
    # Each independent read stamps synthetic ledger.damage at the time of
    # discovery. Hold that clock constant for a byte-for-byte comparison.
    observed = datetime.now(timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return observed.astimezone(tz)

    monkeypatch.setattr(reader, "datetime", Clock)
    raw = metrics.read_raw_run(path)
    original = deepcopy(raw)
    logical, ends = reconcile_with_ends(raw)
    assert raw == original
    assert ends == [e for e in original if e["kind"] == "run.end"]
    assert logical == reconcile_events(raw)
    assert raw == original
    expected = describe(original, logical)
    if issue is None:
        assert expected["issues"] == []
        assert expected["verified"] == expected["confirmed"] == 2
    else:
        assert issue in expected["issues"]

    assert json.dumps(metrics.load_run(path)) == json.dumps(logical)
    report = timing.load(path, include_workload=True)
    assert report.pop("workload") == expected
    assert report == timing.load(path)
    assert metrics.read_raw_run(path) == original

    for event in logical + ends:
        event["worker"] = "changed"
    assert raw == original


def test_repeated_public_record_is_copied_per_occurrence():
    note = {"kind": "note", "worker": "controller"}
    events = reconcile_events([note, note])
    events[0]["worker"] = "other"
    assert events[1]["worker"] == note["worker"] == "controller"


def test_worker_with_only_a_note_still_requires_both_boundaries(tmp_path, monkeypatch):
    raw = metrics.read_raw_run(write_run(tmp_path, "orphan"))
    raw.insert(1, dict(kind="note", worker="gw8", text="orphan"))
    monkeypatch.setattr(metrics, "read_raw_run", lambda path: deepcopy(raw))
    result = timing.load(tmp_path, include_workload=True)
    assert "incomplete_shards" in result["workload"]["issues"]
    assert "incomplete_collection" in result["workload"]["issues"]
    assert timing.compare(result, result)["workload"]["wall_change_pct"] is None


@pytest.mark.parametrize("defect", ["duplicate", "absent", "errors", "count", "wrong_type"])
def test_worker_selection_is_frozen_before_normalization(tmp_path, defect):
    raw = metrics.read_raw_run(write_run(tmp_path, "collected"))
    events = reconcile_events(raw)
    selection = next(row for row in raw if row["kind"] == "collection.end")
    names = selection["nodeids"]
    valid = ShardSummary()
    for event in raw:
        valid.observe(event)
    if defect == "duplicate":
        names[1] = names[0]
    elif defect == "absent":
        del selection["nodeids"]
    elif defect == "errors":
        selection["errors"] = 1
    elif defect == "count":
        selection["selected"] = 1
    else:
        selection["nodeids"] = tuple(names)
    invalid = ShardSummary()
    for event in raw:
        invalid.observe(event)
    assert "collection_mismatch" in describe_shards(invalid, events)["issues"]
    assert describe_shards(valid, events)["issues"] == []
    # Replacing the list later must not repair the recorded defect.
    selection.update(nodeids=["test_save[0]", "test_save[1]"], errors=0, selected=2)
    assert describe(raw, events)["issues"] == []
    assert "collection_mismatch" in describe_shards(invalid, events)["issues"]
