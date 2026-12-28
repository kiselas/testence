"""An address shortcut needs a complete, distinct namespace for every file."""

from unittest.mock import patch

import pytest

from testence.evidence import EvidenceWriter, LedgerIntegrityError, reader
from tests.test_serial_ledger import _revise, _write
from tests.test_variant_comparison import run
from tests.test_xdist_boundaries import damage, idle


def read(directory, *, shortcut, strict=False):
    load = reader.read_pytest_shards if strict else reader.read_run_ledgers
    with patch.object(reader, "_event_issues", wraps=reader._event_issues) as check:
        rows = load(directory)
    check.assert_called_once()
    assert check.call_args.kwargs["unique_addresses"] is shortcut
    return rows


@pytest.mark.parametrize("mode", ["load", "each"])
@pytest.mark.parametrize("strict", [False, True])
def test_one_namespace_per_real_worker(tmp_path, mode, strict):
    directory = run(tmp_path, "complete", mode=mode)
    rows = read(directory, shortcut=True, strict=strict)
    assert not damage(rows)
    assert len({row["event_id"] for row in rows}) == len(rows)
    assert {row["worker"] for row in rows} == {"controller", "gw0", "gw1"}


@pytest.mark.parametrize("other", ["controller:1", "gw0:2"])
@pytest.mark.parametrize("strict", [False, True])
def test_final_record_can_collide_with_earlier_file_or_own_prefix(tmp_path, other, strict):
    directory = idle(tmp_path, change=lambda rows: rows[-1].update(event_id=other))
    rows = read(directory, shortcut=False, strict=strict)
    assert damage(rows) == [
        ("xdist_sequence", "run-gw0.jsonl"),
        ("duplicate_event_id", None),
    ]


def test_identical_canonical_controller_prefixes_still_collide(tmp_path):
    with EvidenceWriter(tmp_path, "alias", worker="") as controller:
        controller.emit("run.start")
        with EvidenceWriter(tmp_path, "alias", worker="controller") as extra:
            extra.emit("note")
        controller.emit("run.end", run_status="passed", exit_code=0)
    assert damage(read(controller.run_dir, shortcut=False)) == [("duplicate_event_id", None)]
    with pytest.raises(LedgerIntegrityError, match="worker does not match ledger"):
        reader.read_pytest_shards(controller.run_dir)


def test_late_worker_marker_requires_checking_unmarked_controller(tmp_path):
    directory = idle(tmp_path, mode=None)
    _revise(directory, lambda rows: rows[0].update(event_id="gw0:4"))
    assert damage(read(directory, shortcut=False)) == [
        ("xdist_sequence", "run.jsonl"),
        ("duplicate_event_id", None),
    ]


def test_lone_controller_marker_checks_the_prefix_and_the_owner(tmp_path):
    directory = _write(tmp_path)

    def change(rows):
        rows[1].update(worker="gw8", event_id="controller:1")
        rows[2].update(kind="collection.end", xdist_dist="load")

    _revise(directory, change)
    assert damage(read(directory, shortcut=False)) == [
        ("xdist_owner", "run.jsonl"),
        ("xdist_sequence", "run.jsonl"),
        ("duplicate_event_id", None),
    ]
    with pytest.raises(LedgerIntegrityError, match="worker does not match ledger"):
        reader.read_pytest_shards(directory)


def test_serial_custom_addresses_still_report_duplicates_without_xdist(tmp_path):
    directory = _write(tmp_path)
    _revise(directory, lambda rows: rows[-1].update(event_id=rows[0]["event_id"]))
    assert damage(read(directory, shortcut=False)) == [("duplicate_event_id", None)]
    with pytest.raises(LedgerIntegrityError, match="duplicate_event_id"):
        reader.read_serial_ledger(directory)


def test_canonical_addresses_do_not_certify_attempt_uniqueness(tmp_path):
    def change(rows):
        for row in rows[1:3]:
            row.update(kind="test.end", case_id="c", variant_id="v", attempt_id="trial")

    # Keep every position and address, but use one terminal identity twice.
    directory = idle(tmp_path, change=change)
    assert damage(read(directory, shortcut=True)) == [("duplicate_terminal", None)]
