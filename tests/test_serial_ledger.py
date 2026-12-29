"""Physical order and manifest integrity are both required for serial review."""

import hashlib
import json
from pathlib import Path

import pytest

from testence import evidence


def _write(tmp_path, *, worker=False):
    writer = evidence.EvidenceWriter(tmp_path, run_id="ordered", worker="")
    writer.emit("run.start")
    if worker:
        extra = evidence.EvidenceWriter(tmp_path, run_id="ordered", worker="gw0")
        extra.emit("note", text="parallel")
        extra.close()
    writer.emit("note", text="first")
    writer.emit("note", text="second")
    writer.emit("run.end", run_status="failed", exit_code=1)
    writer.close()
    return writer.run_dir


def _revise(root, change):
    ledger = root / "run.jsonl"
    rows = [json.loads(line) for line in ledger.read_bytes().splitlines()]
    change(rows)
    data = b"".join((json.dumps(row).encode() if row is not None else b" ") + b"\n" for row in rows)
    ledger.write_bytes(data)
    manifest = root / "manifest.json"
    document = json.loads(manifest.read_bytes())
    document["ledgers"][0].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    manifest.write_text(json.dumps(document), encoding="utf-8")


def test_failed_serial_run_is_read_once_in_physical_order_even_if_clock_moves(
    tmp_path, monkeypatch
):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[2].update(ts="2000-01-01T00:00:00.000Z"))
    assert evidence.read_run_ledgers(root)[0]["text"] == "second"
    opened = []
    original = Path.open

    def track(self, *args, **kwargs):
        if self.parent == root:
            opened.append(self.name)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", track)
    records = evidence.read_serial_ledger(str(root))
    assert opened == ["run.jsonl", "manifest.json"]
    assert [row["seq"] for row in records] == [1, 2, 3, 4]
    assert records[-1]["run_status"] == "failed"


@pytest.mark.parametrize("reader", [evidence.read_run_ledgers, evidence.read_serial_ledger])
@pytest.mark.parametrize("index", [1, 3])
def test_pairs_cannot_stand_in_for_an_event_even_with_matching_digest(tmp_path, reader, index):
    root = _write(tmp_path)

    def replace_object(rows):
        rows[index] = list(rows[index].items())

    _revise(root, replace_object)
    with pytest.raises(evidence.LedgerIntegrityError, match=f"event {index + 1}"):
        reader(root)


def test_all_mixed_id_and_manifest_issues_survive_one_validation_pass(tmp_path):
    root = _write(tmp_path)

    def mix(rows):
        for i, row in enumerate(rows):
            row.update(project_id=f"other-{i}", run_id=f"elsewhere-{i}")
        rows[2]["event_id"] = rows[1]["event_id"]

    _revise(root, mix)
    errors = [e for e in evidence.read_run_ledgers(root) if e["kind"] == "ledger.damage"]
    assert [e["integrity_code"] for e in errors] == [
        "mixed_run_ids",
        "mixed_project_ids",
        "duplicate_event_id",
        "manifest_run_id",
        "manifest_project_id",
    ]


def test_reordered_records_rejected_even_with_fresh_manifest(tmp_path):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows.insert(2, rows.pop(1)))
    assert [row["seq"] for row in evidence.read_run_ledgers(root)] == [1, 2, 3, 4]
    with pytest.raises(evidence.LedgerIntegrityError, match="sequence"):
        evidence.read_serial_ledger(root)


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows[1].update(seq=1),
        lambda rows: rows[0].update(seq=True),
        lambda rows: rows[1].update(seq=2.0),
        lambda rows: rows.pop(2),
        lambda rows: rows.insert(2, None),
        lambda rows: rows[0].update(kind="note"),
        lambda rows: rows[1].update(kind="run.start"),
        lambda rows: rows[2].update(kind="run.end"),
        lambda rows: rows.pop(),
        lambda rows: rows[2].update(kind="ledger.damage"),
        lambda rows: rows[2].pop("kind"),
        lambda rows: rows[2].update(project_id="other-project"),
        lambda rows: rows[2].update(run_id="other-run"),
        lambda rows: rows[2].update(worker="gw0"),
        lambda rows: rows[2].update(source_schema="testence/1"),
        lambda rows: rows[2].update(event_id=rows[1]["event_id"]),
    ],
)
def test_invalid_stream_rejected_with_matching_digest(tmp_path, change):
    root = _write(tmp_path)
    _revise(root, change)
    with pytest.raises(evidence.LedgerIntegrityError):
        evidence.read_serial_ledger(root)


def test_worker_appearing_during_read_rejected_in_serial_review(tmp_path, monkeypatch):
    root = _write(tmp_path)
    original = Path.read_bytes

    def add_worker(self):
        data = original(self)
        if self == root / "run.jsonl":
            (root / "run-gw0.jsonl").write_bytes(data)
        return data

    monkeypatch.setattr(Path, "read_bytes", add_worker)
    with pytest.raises(evidence.LedgerIntegrityError, match="ledger_changed"):
        evidence.read_serial_ledger(root)


@pytest.mark.parametrize(
    "change", ["absent", "digest", "tail", "unlisted", "parallel", "only_worker"]
)
def test_serial_input_requires_verified_controller_only(tmp_path, change):
    root = _write(tmp_path, worker=change == "parallel")
    path = root / "run.jsonl"
    if change == "absent":
        (root / "manifest.json").unlink()
    elif change == "digest":
        path.write_bytes(b" " + path.read_bytes())
    elif change == "tail":
        path.write_bytes(path.read_bytes() + b"{")
    elif change == "unlisted":
        (root / "run-gw0.jsonl").write_bytes(path.read_bytes())
    elif change == "only_worker":
        path.rename(root / "run-gw0.jsonl")
    else:
        normal = evidence.read_run_ledgers(root)
        assert any(row["worker"] == "gw0" for row in normal)
        assert not any(row["kind"] == "ledger.damage" for row in normal)
    with pytest.raises(evidence.LedgerIntegrityError):
        evidence.read_serial_ledger(root)
