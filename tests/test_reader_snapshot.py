"""Each shard must be validated against exactly the bytes used for its events."""

import json
from collections import Counter
from pathlib import Path

import pytest

from testence.evidence import EvidenceWriter, ledger_paths, read_run_ledgers
from testence.export import LoadedRun
from testence.metrics import load_run


def _write(tmp_path, workers=0):
    controller = EvidenceWriter(tmp_path, run_id="snapshot", worker="")
    controller.emit("run.start")
    for worker_id in range(workers):
        w = EvidenceWriter(tmp_path, run_id="snapshot", worker=f"gw{worker_id}")
        w.emit("note", text="Из журнала")
        w.close()
    controller.emit("note", text="original")
    controller.emit("run.end", run_status="passed", exit_code=0)
    controller.close()
    return controller.run_dir


def _codes(events):
    return {e["integrity_code"] for e in events if e["kind"] == "ledger.damage"}


@pytest.mark.parametrize("workers", [0, 1, 4])
def test_one_content_read_per_shard(tmp_path, monkeypatch, workers):
    root = _write(tmp_path, workers)
    shards = ledger_paths(root)
    assert len(shards) == workers + 1
    counts = Counter()
    original = Path.open

    def counted(self, *args, **kwargs):
        if self in shards:
            counts[self] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counted)
    run = LoadedRun.from_directory(root)
    assert not run.integrity_errors
    assert counts == Counter(shards)
    assert sum(e["kind"] == "note" for e in run.events) == workers + 1


@pytest.mark.parametrize("worker", [False, True])
def test_manifest_cannot_validate_different_bytes(tmp_path, monkeypatch, worker):
    root = _write(tmp_path, workers=int(worker))
    target = ledger_paths(root)[-1]
    old = target.read_bytes()
    marker = b"gw0" if worker else b"original"
    changed = old.replace(marker, b"gw1" if worker else b"modified")
    assert changed != old and len(changed) == len(old)
    original = Path.read_bytes
    reads = 0

    def different_snapshot(self):
        nonlocal reads
        data = original(self)
        if self == target:
            reads += 1
            if reads == 1:
                return changed
        return data

    monkeypatch.setattr(Path, "read_bytes", different_snapshot)
    events = load_run(root)
    assert "manifest_digest" in _codes(events)
    assert events[-1]["run_status"] == "incomplete"
    assert reads == 1


@pytest.mark.parametrize("action", ["append", "swap", "remove", "new_worker"])
def test_late_changes_during_parse_are_not_certified(tmp_path, monkeypatch, action):
    from testence.evidence import reader

    root = _write(tmp_path)
    ledger = root / "run.jsonl"
    parse = reader.kernels.parse_ledger

    def change(data):
        result = parse(data)
        if action == "append":
            with ledger.open("ab") as file:
                file.write(b"\n")
        elif action == "swap":
            replacement = tmp_path / "replacement"
            replacement.write_bytes(data.replace(b"original", b"modified"))
            replacement.replace(ledger)
        elif action == "remove":
            ledger.unlink()
        else:
            (root / "run-gw0.jsonl").write_bytes(data)
        return result

    monkeypatch.setattr(reader.kernels, "parse_ledger", change)
    events = load_run(root)
    assert "ledger_changed" in _codes(events)
    assert events[-1]["run_status"] == "incomplete"


@pytest.mark.parametrize("tail", [b'{"incomplete":', b"\xe2\x82"])
def test_torn_tail_counts_towards_full_digest(tmp_path, tail):
    import hashlib

    root = _write(tmp_path)
    ledger = root / "run.jsonl"
    full = ledger.read_bytes() + tail
    ledger.write_bytes(full)
    assert _codes(read_run_ledgers(root)) == {"manifest_digest", "torn_tail"}
    manifest = root / "manifest.json"
    document = json.loads(manifest.read_text("utf-8"))
    document["ledgers"][0].update(bytes=len(full), sha256=hashlib.sha256(full).hexdigest())
    manifest.write_text(json.dumps(document), encoding="utf-8")
    events = read_run_ledgers(root)
    assert _codes(events) == {"torn_tail"}
    assert any(e.get("text") == "original" for e in events)
    assert all(tail.decode("utf-8", "replace") not in e.get("error", "") for e in events)


def test_vanishing_worker_does_not_discard_surviving_evidence(tmp_path, monkeypatch):
    root = _write(tmp_path, workers=2)
    controller, first, second = ledger_paths(root)
    original = Path.read_bytes

    def remove_worker(self):
        if self == controller:
            first.unlink()
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", remove_worker)
    events = load_run(root)
    assert _codes(events) >= {"ledger_changed", "manifest_shards"}
    assert events[-1]["run_status"] == "incomplete"
    assert second.is_file()
    assert any(e.get("worker") == "gw1" and e["kind"] == "note" for e in events)


def test_unrelated_file_while_reading_does_not_invalidate_run(tmp_path, monkeypatch):
    root = _write(tmp_path)
    (root / "run-not-a-shard.jsonl").mkdir()
    original = Path.read_bytes

    def add_report(self):
        (root / "report.html").write_text("report", encoding="utf-8")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", add_report)
    assert not _codes(read_run_ledgers(root))
