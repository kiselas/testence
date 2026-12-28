"""Physical xdist evidence must survive a complete manifest and clock merge."""

import json

import pytest

from testence.evidence import EvidenceWriter, LedgerIntegrityError, reader
from testence.evidence.reconcile import reconcile_events
from testence.metrics import load_run
from tests.test_serial_ledger import _revise, _write
from tests.test_variant_comparison import run


def damage(rows):
    return [(e["integrity_code"], e.get("path")) for e in rows if e["kind"] == "ledger.damage"]


@pytest.mark.parametrize("mode,passed", [("each", 4), ("load", 2)])
def test_complete_results_cannot_hide_missing_ends(tmp_path, mode, passed):
    directory = run(tmp_path, "bad", mode=mode, fault="no worker end")
    issues = [("xdist_end", f"run-gw{i}.jsonl") for i in range(2)]
    assert damage(reader.read_run_ledgers(directory)) == issues
    assert damage(reader.read_pytest_shards(directory)) == issues
    logical = load_run(directory)
    assert logical[-1]["run_status"] == "incomplete"
    assert logical[-1]["passed"] == passed
    assert reconcile_events(logical) == logical


def idle(tmp_path, *, change=None, crash=None, worker_end=True, mode="load"):
    # The controller seals the worker's actual bytes, including any omission.
    with EvidenceWriter(tmp_path, "idle", worker="") as controller:
        controller.emit("run.start", **({"xdist_dist": mode} if mode else {}))
        with EvidenceWriter(tmp_path, "idle", worker="gw0") as worker:
            worker.emit("run.start")
            worker.emit(
                "collection.end",
                selected=0,
                cases=[],
                nodeids=[],
                xdist_workers=1,
                xdist_dist="load",
            )
            worker.emit("api.request", method="POST")
            if worker_end:
                worker.emit("run.end", run_status="passed", exit_code=0)
        if change:
            rows = [json.loads(line) for line in worker.path.read_bytes().splitlines()]
            change(rows)
            worker.path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
        if crash:
            controller.emit("worker.crash", **crash)
        controller.emit("run.end", run_status="passed", exit_code=0)
    return controller.run_dir


@pytest.mark.parametrize(
    "change,code",
    [
        (lambda rows: rows.pop(2), "xdist_sequence"),
        (lambda rows: rows[2].update(seq=9), "xdist_sequence"),
        (lambda rows: rows[2].update(event_id="other:3"), "xdist_sequence"),
        (lambda rows: rows[0].update(kind="note"), "xdist_start"),
        (lambda rows: rows[0].update(synthetic=True), "xdist_start"),
        (lambda rows: rows[2].update(kind="run.start"), "xdist_start"),
        (lambda rows: rows[2].update(kind="run.end"), "xdist_end"),
        (lambda rows: rows[-1].update(synthetic=True), "xdist_end"),
        (lambda rows: rows[-1].update(kind="note"), "xdist_end"),
    ],
)
def test_worker_collection_alone_enables_physical_checks(tmp_path, change, code):
    directory = idle(tmp_path, change=change, mode=None)
    assert damage(reader.read_run_ledgers(directory)) == [(code, "run-gw0.jsonl")]
    assert load_run(directory)[-1]["run_status"] == "incomplete"


@pytest.mark.parametrize(
    "crash", [None, {"crashed_worker": "gw1"}, {"crashed_worker": "gw0", "synthetic": True}]
)
def test_idle_worker_needs_exact_crash_receipt(tmp_path, crash):
    directory = idle(tmp_path, worker_end=False, crash=crash)
    assert damage(reader.read_run_ledgers(directory)) == [("xdist_end", "run-gw0.jsonl")]


def test_crash_excuses_only_absence_of_end(tmp_path):
    crash = {"crashed_worker": "gw0"}
    directory = idle(tmp_path / "lost", worker_end=False, crash=crash)
    assert not damage(reader.read_pytest_shards(directory))
    early = idle(
        tmp_path / "early",
        worker_end=False,
        crash=crash,
        change=lambda rows: rows[1].update(kind="run.end"),
    )
    assert damage(reader.read_run_ledgers(early)) == [("xdist_end", "run-gw0.jsonl")]


def test_worker_cannot_supply_own_crash_receipt(tmp_path):
    directory = idle(
        tmp_path,
        worker_end=False,
        change=lambda rows: rows[2].update(
            kind="worker.crash", crashed_worker="gw0", worker="controller"
        ),
    )
    assert {code for code, _ in damage(reader.read_run_ledgers(directory))} == {
        "each_handoff",
        "xdist_owner",
        "xdist_end",
    }
    with pytest.raises(LedgerIntegrityError, match="worker does not match ledger"):
        reader.read_pytest_shards(directory)


def test_controller_cannot_hide_behind_worker_end(tmp_path):
    directory = idle(tmp_path)
    _revise(directory, lambda rows: rows[0].update(kind="note"))
    assert damage(reader.read_run_ledgers(directory)) == [("xdist_start", "run.jsonl")]


def test_clocks_do_not_define_boundaries_or_change_direct_writer_protocol(tmp_path):
    directory = idle(
        tmp_path / "clock", change=lambda rows: rows[-1].update(ts="2000-01-01T00:00:00.000Z")
    )
    rows = reader.read_run_ledgers(directory)
    assert rows[0]["kind"] == "run.end"
    assert not damage(rows)
    assert not damage(reader.read_pytest_shards(_write(tmp_path / "direct", worker=True)))


def test_resolved_alias_cannot_silently_replace_a_snapshot(tmp_path, monkeypatch):
    directory = idle(tmp_path)
    paths = reader.ledger_paths(directory)
    monkeypatch.setattr(reader, "ledger_paths", lambda _: [*paths, paths[-1]])
    with pytest.raises(LedgerIntegrityError, match="duplicate resolved ledger"):
        reader.read_run_ledgers(directory)
