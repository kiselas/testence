"""Preserve clock order without sorting a stream whose order is already known."""

import json
from unittest.mock import patch

import pytest

from testence.evidence import reader
from tests.test_serial_ledger import _revise, _write


@pytest.mark.parametrize(
    "stamps,numbers,needs_sort",
    [
        (["a", "b", "c", "d"], [1, 2, 3, 4], False),
        (["a", "b", "c", "d"], [3, 2, 1, -1], False),
        (["", "a", "a", "a"], [-1, 1, 1, 2], False),
        (["a", "a", "a", "a"], [1, 2, 3, 2], True),
        (["a", "a", "a", "a"], [1, 2, 1, 2], True),
        (["a", "b", "c", "a"], [1, 2, 3, 4], True),
        (["b", "a", "b", "a"], [4, 3, 2, 1], True),
        ([2, 10, 10, 2], [1, 2, 3, 4], True),
        (["a", "a", "b", None], [1, 2, 3, 4], True),
        (["a", "a", "b", []], [1, 2, 3, 4], True),
        (["a", "a", "b", {"key": "str"}], [1, 2, 3, 4], True),
    ],
)
def test_chronological_only_when_requested(tmp_path, stamps, numbers, needs_sort):
    root = _write(tmp_path)

    def change(rows):
        for row, stamp, number in zip(rows, stamps, numbers, strict=True):
            row.update(ts=stamp, seq=number)

    _revise(root, change)
    physical = reader.read_pytest_shards(root)
    assert [r["ts"] for r in physical] == stamps
    assert [r["seq"] for r in physical] == numbers
    expected = sorted(physical, key=lambda r: (str(r["ts"] or ""), int(r["seq"] or 0)))
    with patch.object(reader, "order_run_events", wraps=reader.order_run_events) as sort:
        actual = reader.read_run_ledgers(root)
    assert sort.call_count == int(needs_sort)
    assert actual == expected
    assert not any(e["kind"] == "ledger.damage" for e in actual)


@pytest.mark.parametrize("clock", ["missing", "numeric", "legacy_sequence"])
def test_legacy_conversion_still_applies_at_the_last_record(tmp_path, clock):
    rows = [
        dict(v="testence/1", run="clock", kind="note", ts="x", seq=9),
        dict(v="testence/1", run="clock", kind="note", ts="x", seq=12),
    ]
    if clock == "missing":
        rows[-1].pop("ts")
    elif clock == "numeric":
        rows[-1]["ts"] = 22
    else:
        rows[0]["seq"] = "9"
        rows[-1]["seq"] = "12"
    (tmp_path / "run.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    with patch.object(reader, "order_run_events", wraps=reader.order_run_events) as sort:
        actual = reader.read_run_ledgers(tmp_path)
    assert sort.call_count == 1
    assert [int(e["seq"]) for e in actual] == ([9, 12] if clock == "legacy_sequence" else [12, 9])


@pytest.mark.parametrize("fault", ["tail", "manifest", "duplicate"])
def test_reader_damage_participates_in_the_final_order(tmp_path, fault):
    root = _write(tmp_path)

    def change(rows):
        for row in rows:
            row["ts"] = "9999-12-31T23:59:59Z"
        if fault == "duplicate":
            rows[-1]["event_id"] = rows[0]["event_id"]

    _revise(root, change)
    if fault == "tail":
        with (root / "run.jsonl").open("ab") as stream:
            stream.write(b'{"kind":')
    if fault == "manifest":
        (root / "manifest.json").write_text("{}", encoding="utf-8")
    actual = reader.read_run_ledgers(root)
    assert actual[0]["kind"] == "ledger.damage"
    errors = {r["integrity_code"] for r in actual if r["kind"] == "ledger.damage"}
    assert {"tail": "torn_tail", "manifest": "manifest_schema", "duplicate": "duplicate_event_id"}[
        fault
    ] in errors
    assert [r["seq"] for r in actual if r["kind"] != "ledger.damage"] == [1, 2, 3, 4]


def test_worker_merge_is_stable_across_tied_clocks(tmp_path, monkeypatch):
    from testence.evidence import events

    monkeypatch.setattr(events, "_utc_now_iso", lambda: "2026-01-01T00:00:00Z")
    root = _write(tmp_path, worker=True)
    physical = reader.read_pytest_shards(root)
    assert [r["seq"] for r in physical] == [1, 2, 3, 4, 1]
    expected = sorted(physical, key=lambda r: (r["ts"], r["seq"]))
    actual = reader.read_run_ledgers(root)
    assert actual == expected
    assert [r["worker"] for r in actual[:2]] == ["controller", "gw0"]
