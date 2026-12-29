"""Preserve per-attempt workload accounting when workers repeat their selections."""

import hashlib
import json
from copy import deepcopy

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_workload import comparison, describe
from tests.test_timing_workload import write_run


@pytest.fixture
def saved(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "workload", polls=[(4, 3), (2, 1)]))
    events = reconcile_events(raw)
    assert not describe(raw, events)["issues"]
    return raw, events


def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def test_fixed_fields_keep_original_wire_order_and_ordinals(saved):
    raw, events = saved
    operations, declarations, observations, polling = [], [], [], []
    for i, calls in enumerate([4, 2]):
        owner = ("local", "save", str(i))
        declarations.append((*owner, f"test_save[{i}]", "a.state", "state", "api", "True"))
        observations.append((*owner, "state", "a.state", "api", "passed"))
        operations.extend(
            [
                (*owner, "1", "step.end", "fill", "returned", ""),
                (*owner, "2", "step.end", "click", "returned", ""),
                (*owner, "3", "api.request", "GET", ""),
                (*owner, "4", "api.request", "GET", ""),
            ]
        )
        polling.append((*owner, "api.request", "4", str(calls)))
        polling.append((*owner, "oracle", "4", "1", str(calls - 1)))
    result = describe(raw, events)
    assert result["operations"] == digest(operations)
    assert result["polling"] == digest(polling)
    assert result["declarations"] == digest(declarations)
    assert result["observations"] == digest(observations)


def reject(work, reason):
    assert reason in work["issues"]
    report = comparison({"workload": work, "wall_ms": 1000}, {"workload": work, "wall_ms": 400})
    assert report["wall_change_pct"] is None


@pytest.mark.parametrize("kind", ["note", "step.start", "step.end", "test.phase", "assertion"])
def test_worker_with_only_one_ordinary_record_still_counts(saved, kind):
    raw, events = saved
    raw.append({"worker": "gw2", "kind": kind})
    reject(describe(raw, events), "incomplete_shards")


@pytest.mark.parametrize("field", ["project_id", "case_id", "variant_id"])
def test_invalid_equal_numeric_scope_does_not_replace_the_recorded_owner(saved, field):
    raw, events = saved
    for event in events:
        if event.get("nodeid") == "test_save[0]":
            event[field] = 1
    before = describe(raw, events)
    reject(before, "invalid_operations")
    next(e for e in events if e["kind"] == "test.start")[field] = True
    after = describe(raw, events)
    reject(after, "invalid_operations")
    assert before["operations"] == after["operations"]
    assert before["polling"] == after["polling"]


@pytest.mark.parametrize("damage", ["duplicate", "absent", "different", "same", "reverse"])
def test_last_of_three_worker_inventories_is_still_checked(saved, damage):
    saved_raw, _ = saved
    selected = next(e for e in saved_raw if e["kind"] == "collection.end")
    begin = next(e for e in saved_raw if e["kind"] == "run.start")
    end = next(e for e in saved_raw if e["kind"] == "run.end")
    workers = ["gw0", "gw1", "gw2"]
    inventories = [dict(deepcopy(selected), worker=w) for w in workers]
    left, right = [
        [dict(e, worker=w) for e in saved_raw if e.get("test") == f"test_save[{i}]"]
        for i, w in enumerate(workers[:2])
    ]
    # gw1 finishes before gw0. gw2 collects both tests but runs neither.
    raw = [
        begin,
        *(dict(begin, worker=w) for w in workers),
        *inventories,
        left[0],
        *right,
        *left[1:],
        *(dict(end, worker=w) for w in workers),
        end,
    ]
    events = reconcile_events(raw)
    assert not describe(raw, events)["issues"]
    last = inventories[-1]
    names = last["nodeids"]
    if damage == "duplicate":
        names[1] = names[0]
    elif damage == "absent":
        del last["nodeids"]
    elif damage == "different":
        names[0] = "private-other"
    elif damage == "reverse":
        names.reverse()
    result = describe(raw, events)
    if damage in {"same", "reverse"}:
        assert result["issues"] == []
    else:
        reject(result, "collection_mismatch")
        assert "private-other" not in json.dumps(result)


@pytest.mark.parametrize("flag", ["reused", "skipped"])
def test_page_notes_still_exclude_session_and_reused_or_skipped_pages(saved, flag):
    raw, events = saved
    page = next(e for e in events if e["kind"] == "note" and e.get("test"))
    page[flag] = True
    projected = describe(raw, events)
    assert projected["page_total_ms"] == 30
    assert projected["test_pages"] == 1
