"""Only independent, order-preserving worker histories can share reconciliation."""

import json
from typing import Any

import pytest

from testence import variant_comparison as variants
from testence.comparison import ComparisonError, compare_runs
from testence.evidence import events, reader, reconcile
from tests.test_combined_comparison import bound


@pytest.fixture
def tied(monkeypatch):
    monkeypatch.setattr(events, "_utc_now_iso", lambda: "2026-12-01T10:00:00.000Z")


def track_merges(monkeypatch):
    calls = []
    original = reconcile._reconcile

    def counted(rows, **kwargs):
        calls.append(kwargs["copy_events"])
        return original(rows, **kwargs)

    monkeypatch.setattr(reconcile, "_reconcile", counted)
    monkeypatch.setattr(variants, "_reconcile", counted)
    return calls


def test_tied_clocks_use_one_merge_per_side_without_losing_assertions(tmp_path, tied, monkeypatch):
    a = bound(tmp_path, "old", mode="load")
    b = bound(
        tmp_path, "new", [("green", dict(failed=())), ("red", dict(omit=("record",)))], mode="load"
    )
    assert reader.read_run_ledgers(a) != reader.read_pytest_shards(a)
    before = {p: p.read_bytes() for root in (a, b) for p in root.glob("run*.jsonl")}
    inventory = variants.compare_variants(a, b)
    proof = compare_runs(a, b)
    assert proof["counts"]["lost_required"] == 1
    calls = track_merges(monkeypatch)
    report = variants.compare_all(a, b)
    assert report["changed"] and report["variants"] == inventory
    assert report["assertions"] == proof
    assert calls == [False, False]
    assert all(p.read_bytes() == data for p, data in before.items())


@pytest.mark.parametrize("mode", [None, "load"])
def test_assertion_clock_reversal_keeps_both_orders(tmp_path, tied, monkeypatch, mode):
    a = bound(tmp_path, "old", mode=mode)
    original = events.Event.stamp

    def stamp(event, seq):
        original(event, seq)
        if event.kind == "assertion":
            event.ts = "2001-01-01T00:00:00.000Z"

    monkeypatch.setattr(events.Event, "stamp", stamp)
    b = bound(tmp_path, "new", mode=mode)
    assert variants.compare_variants(a, b)["preserved"]
    with pytest.raises(ComparisonError, match="current"):
        compare_runs(a, b)
    calls = track_merges(monkeypatch)
    with pytest.raises(ComparisonError, match="current"):
        variants.compare_all(a, b)
    assert calls == [False, True, False]


def test_clock_order_cannot_repair_invalid_physical_sequence(tmp_path, tied, monkeypatch):
    a = bound(tmp_path, "old", mode="load")
    original = events.Event.to_json

    def encode(event):
        line = original(event)
        if event.worker != "gw0" or event.seq not in (4, 5):
            return line
        # Leave the writer's sequence counter and manifest calculation alone.
        row = json.loads(line)
        row["seq"] = 9 - event.seq
        row["event_id"] = f"gw0:{row['seq']}"
        return json.dumps(row, separators=(",", ":"))

    monkeypatch.setattr(events.Event, "to_json", encode)
    b = bound(tmp_path, "new", mode="load")
    seqs = [r["seq"] for r in reader.read_pytest_shards(b) if r["worker"] == "gw0"]
    expected = list(range(1, len(seqs) + 1))
    expected[3:5] = [5, 4]
    assert seqs == expected
    with pytest.raises(ComparisonError, match="current: damaged, synthetic or repeated execution"):
        variants.compare_all(a, b)


def test_tied_worst_status_cannot_hide_controller_damage(tmp_path, tied, monkeypatch):
    a = bound(tmp_path, "old", mode="load")
    original = events.Event.stamp

    def stamp(event, seq):
        original(event, seq)
        if event.worker == "controller" and event.kind == "run.end":
            event.ts = "2026-12-01T10:01:00.000Z"
            event.payload["integrity_errors"] = [{"code": "damaged"}]

    monkeypatch.setattr(events.Event, "stamp", stamp)
    b = bound(tmp_path, "new", mode="load")
    for compare in (variants.compare_variants, variants.compare_all):
        with pytest.raises(ComparisonError, match="current"):
            compare(a, b)


@pytest.mark.parametrize(
    "field,value",
    [
        ("display_name", "alternate"),
        ("parameters", {"choice": "other"}),
        ("proof_id", "other"),
    ],
)
def test_disagreement_outside_selection_keys_keeps_independent_views(
    tmp_path, tied, monkeypatch, field, value
):
    a = bound(tmp_path, "old", mode="load")
    original = events.Event.stamp

    def stamp(event, seq):
        original(event, seq)
        if event.kind == "collection.end" and event.worker == "gw1":
            event.payload["cases"][0][field] = value

    monkeypatch.setattr(events.Event, "stamp", stamp)
    b = bound(tmp_path, "new", mode="load")
    inventory = variants.compare_variants(a, b)
    proof = compare_runs(a, b)
    calls = track_merges(monkeypatch)
    report = variants.compare_all(a, b)
    assert report["variants"] == inventory and report["assertions"] == proof
    assert calls == [False, True, False]


@pytest.mark.parametrize(
    "change",
    [
        {"attempt_id": "attempt-gw10-1"},
        {"attempt_id": None},
        {"case_id": ""},
        {"variant_id": None},
        {"kind": "worker.handoff"},
        {"seq": 3},
    ],
)
def test_foreign_or_incomplete_histories_need_independent_orders(change):
    event: dict[str, Any] = dict(
        kind="assertion",
        worker="gw1",
        seq=1,
        test="check",
        attempt_id="attempt-gw1-1",
        case_id="save",
        variant_id="green",
    )
    assert variants._worker_local_merge([event])
    assert not variants._worker_local_merge([{**event, **change}])


@pytest.mark.parametrize("mode", [None, "load"])
@pytest.mark.parametrize("clock", ["tied", "empty", "missing", "null", "mixed", "numeric"])
def test_assertion_projection_keeps_exact_event_order(tmp_path, tied, monkeypatch, mode, clock):
    root = bound(tmp_path, "sample", mode=mode)
    rows = reader.read_pytest_shards(root)
    if clock == "empty":
        for row in rows:
            row["ts"] = ""
    elif clock == "numeric":
        # Lexical order of numbers converted to strings differs from numeric order.
        for row in rows:
            row["ts"] = 10 if row["seq"] <= 2 else 2
    elif clock == "missing":
        rows[0].pop("ts")
    elif clock == "null":
        rows[0]["ts"] = None
    elif clock == "mixed":
        rows[0]["ts"] = 1
    expected = rows.copy()
    reader.order_run_events(expected)
    if mode and clock == "tied":
        # A time-only key loses cross-worker sequence ordering. Also keep
        # physical shard order wherever both the timestamp and seq match.
        assert rows != expected
        assert [e["worker"] for e in expected[:3]] == [e["worker"] for e in rows if e["seq"] == 1]
    observed = []
    merge = variants._reconcile

    def capture(ordered, **kwargs):
        observed.extend(ordered)
        return merge(ordered, **kwargs)

    monkeypatch.setattr(variants, "_reconcile", capture)
    variants._validated(rows, chronological=True)
    assert len(observed) == len(expected)
    assert all(a is b for a, b in zip(observed, expected, strict=True))


@pytest.mark.parametrize("worker", ["gw01", "gw0-extra", "gw1000000", "controller2", None, 0])
def test_unseen_worker_still_requires_a_valid_name(tmp_path, tied, worker):
    root = bound(tmp_path, "sample", mode="load")
    rows = reader.read_pytest_shards(root)
    for row in rows:
        if row["worker"] == "gw1":
            row["worker"] = worker
            row["event_id"] = f"{worker}:{row['seq']}"
            if row.get("attempt_id"):
                row["attempt_id"] = row["attempt_id"].replace("attempt-gw1-", f"attempt-{worker}-")
    reason = (
        "damaged, synthetic or repeated execution"
        if isinstance(worker, str)
        else "invalid or unreadable pytest evidence"
    )
    with pytest.raises(ComparisonError, match=f"current: {reason}"):
        with variants._checking("current"):
            variants._validated(rows, chronological=True)
