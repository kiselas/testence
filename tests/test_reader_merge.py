"""Keep the optimized merge identical to the converting clock key for every shard."""

import hashlib
import json
from unittest.mock import patch

import pytest

from testence.evidence import reader
from tests.test_serial_ledger import _revise, _write


def _set_clock(rows, stamp):
    for row in rows:
        row["ts"] = stamp


def _last_shard(root, update):
    path = root / "run-gw0.jsonl"
    row = json.loads(path.read_bytes())
    update(row)
    data = json.dumps(row).encode() + b"\n"
    path.write_bytes(data)
    manifest = root / "manifest.json"
    document = json.loads(manifest.read_bytes())
    entry = next(item for item in document["ledgers"] if item["path"] == path.name)
    entry.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    manifest.write_text(json.dumps(document), encoding="utf-8")


@pytest.mark.parametrize("stamp", ["", "clock", "Я", "0000", "9999"])
def test_worker_merge_skips_clock_conversion_only_after_full_scan(tmp_path, stamp):
    root = _write(tmp_path, worker=True)
    _revise(root, lambda rows: _set_clock(rows, "clock"))
    _last_shard(root, lambda row: row.update(ts=stamp, seq=2))
    physical = reader.read_pytest_shards(root)
    expected = sorted(physical, key=lambda e: (e["ts"], e["seq"]))
    assert physical[-1]["worker"] == "gw0"
    with patch.object(reader, "_clock_key", side_effect=AssertionError("unexpected conversion")):
        actual = reader.read_run_ledgers(root)
    assert actual == expected
    if stamp == "clock":
        assert [e["worker"] for e in actual if e["seq"] == 2] == ["controller", "gw0"]


@pytest.mark.parametrize("stamp", [None, 42, False, [], {"x": 1}, "missing"])
def test_noncanonical_last_clock_requires_conversion_for_whole_merge(tmp_path, stamp):
    root = _write(tmp_path, worker=True)

    def change(row):
        if stamp == "missing":
            row.pop("ts")
        else:
            row["ts"] = stamp

    _last_shard(root, change)
    physical = reader.read_pytest_shards(root)
    expected = sorted(physical, key=lambda e: (str(e.get("ts") or ""), int(e["seq"])))
    with patch.object(reader, "_clock_key", wraps=reader._clock_key) as conversion:
        actual = reader.read_run_ledgers(root)
    assert conversion.call_count == len(physical)
    assert actual == expected


def test_legacy_sequence_in_last_shard_compares_numerically(tmp_path):
    for worker, seq in (("controller", "11"), ("gw0", "2")):
        row = dict(v="testence/1", run="same", kind="note", ts="same", worker=worker, seq=seq)
        name = "run.jsonl" if worker == "controller" else "run-gw0.jsonl"
        (tmp_path / name).write_text(json.dumps(row) + "\n", encoding="utf-8")
    rows = reader.read_run_ledgers(tmp_path)
    assert [row["worker"] for row in rows] == ["gw0", "controller"]


@pytest.mark.parametrize("fault", ["tail", "duplicate", "manifest"])
def test_worker_damage_stays_visible_and_ordered(tmp_path, fault):
    root = _write(tmp_path, worker=True)
    _revise(root, lambda rows: _set_clock(rows, "9999"))
    event_id = reader.read_pytest_shards(root)[0]["event_id"]

    def change(row):
        row["ts"] = "9999"
        if fault == "duplicate":
            row["event_id"] = event_id

    _last_shard(root, change)
    if fault == "tail":
        with (root / "run-gw0.jsonl").open("ab") as stream:
            stream.write(b'{"kind":')
    if fault == "manifest":
        (root / "manifest.json").unlink()
    rows = reader.read_run_ledgers(root)
    codes = [e["integrity_code"] for e in rows if e["kind"] == "ledger.damage"]
    assert {"tail": "torn_tail", "duplicate": "duplicate_event_id", "manifest": "missing_manifest"}[
        fault
    ] in codes
    assert rows[0]["kind"] == "ledger.damage"
    assert [e["worker"] for e in rows if e["kind"] != "ledger.damage"] == [
        "controller",
        "gw0",
        "controller",
        "controller",
        "controller",
    ]
