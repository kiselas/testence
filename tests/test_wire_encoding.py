"""Wire bytes, completion boundaries and redaction survive encoder reuse."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from testence import SCHEMA_VERSION
from testence.evidence import EvidenceWriter
from testence.evidence.events import Event


def wire(event):
    doc = dict(event.payload)
    doc.update(
        v=SCHEMA_VERSION,
        run=event.run,
        run_id=event.run,
        project_id=event.project_id,
        worker=event.worker,
        event_id=f"{event.worker}:{event.seq}",
        seq=event.seq,
        ts=event.ts,
        kind=event.kind,
    )
    if event.test is not None:
        doc["test"] = event.test
    return (json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


@pytest.mark.parametrize("test", [None, "", "тест 🚀"])
def test_concurrent_encodings_preserve_wire_order_and_latest_payload(test):
    def encode(i):
        item = {"index": i}
        event = Event(
            kind="note",
            run=f"run-{i}",
            test=test,
            seq=i,
            payload={
                "run_id": "old",
                "text": '\r\n\u0000\t\\"雪',
                "worker": "old",
                "items": [item, item],
                "ts": "old",
                "kind": "old",
                "v": "old",
            },
        )
        assert (event.to_json() + "\n").encode() == wire(event)
        item["index"] = -i
        assert (event.to_json() + "\n").encode() == wire(event)
        assert event.payload["run_id"] == "old"
        return json.loads(event.to_json())["items"][0]["index"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(encode, range(1, 33))) == list(range(-1, -33, -1))


def test_encoder_failure_is_local():
    event = Event(kind="note", run="scope")
    event.payload["self"] = event.payload
    with pytest.raises(ValueError, match="Circular reference"):
        event.to_json()
    event.payload.clear()
    event.payload["source_schema"] = "testence/1"
    with pytest.raises(ValueError, match="source_schema"):
        event.to_json()
    event.payload.clear()
    assert (event.to_json() + "\n").encode() == wire(event)


@pytest.mark.parametrize("worker", ["", "gw0"])
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize("durability", ["test", "step"])
def test_appended_bytes_cover_exact_flushed_prefix(tmp_path, worker, deferred, durability):
    with EvidenceWriter(tmp_path, "append", worker=worker) as previous:
        first = previous.emit("note", text="предыдущая запись")
    with EvidenceWriter(
        tmp_path, "append", worker=worker, deferred=deferred, durability=durability
    ) as writer:
        writer.remember_secret("synthetic-value")
        second = writer.emit("note", text="🚀\r\n雪 synthetic-value")
        initial = wire(first)
        prefix = initial + wire(second)
        assert b"synthetic-value" not in prefix and "雪".encode() in prefix
        assert writer.path.read_bytes() == (initial if deferred else prefix)
        second.payload["text"] = "changed after serialization"
        writer.activate()
        checkpoint = writer.ledger_checkpoint()
        assert checkpoint == dict(
            path=writer.path.name, bytes=len(prefix), sha256=hashlib.sha256(prefix).hexdigest()
        )
        last = writer.emit("note", text="é", ok=False)
        final = prefix + wire(last)
        assert writer.path.read_bytes() == final
        assert writer.ledger_checkpoint()["sha256"] == hashlib.sha256(final).hexdigest()
    assert checkpoint["bytes"] == len(prefix) and final.count(b"\n") == 3


@pytest.mark.parametrize("fault", ["short", "write", "flush", "sync", None])
def test_digest_advances_only_after_completed_binary_append(tmp_path, monkeypatch, fault):
    writer = EvidenceWriter(tmp_path, "bounds", deferred=True)
    sink = Mock()
    writer._fh = sink
    line = "é🚀\n"
    raw = line.encode()
    sink.write.return_value = len(raw) - (fault == "short")
    if fault == "write":
        sink.write.side_effect = OSError("write")
    if fault == "flush":
        sink.flush.side_effect = OSError("flush")
    sync = Mock(side_effect=OSError("sync") if fault == "sync" else None)
    monkeypatch.setattr("testence.evidence.writer.os.fsync", sync)
    if fault:
        with pytest.raises(OSError):
            writer._append(raw)
        assert not writer.active
        for action in (writer.activate, writer.ledger_checkpoint, lambda: writer.emit("run.end")):
            with pytest.raises(OSError, match="cannot continue"):
                action()
    else:
        writer._append(raw)
    sink.write.assert_called_once_with(raw)
    assert sink.flush.call_count == int(fault not in ("write", "short"))
    assert sync.call_count == int(fault in ("sync", None))
    completed = b"" if fault else raw
    assert writer._ledger_bytes == len(completed)
    assert writer._ledger_sha.digest() == hashlib.sha256(completed).digest()


@pytest.mark.parametrize("deferred", [False, True])
def test_encoding_failure_does_not_consume_a_number_or_queued_record(tmp_path, deferred):
    with EvidenceWriter(tmp_path, "invalid", worker="", deferred=deferred) as writer:
        received: list[dict] = []
        writer.add_listener(received.append)
        first = writer.emit("note", text="first")
        with pytest.raises(UnicodeEncodeError):
            writer.emit("note", text="\ud800")
        last = writer.emit("note", text="last")
        assert [e["seq"] for e in received] == [1, 2]
        if deferred:
            assert not writer.path.exists()
        writer.activate()
        assert writer.path.read_bytes() == wire(first) + wire(last)


@pytest.mark.parametrize("tail", [b'{"v":"testence/2"', b"{}", b"\xe2\x82"])
def test_new_session_does_not_complete_an_unterminated_tail(tmp_path, tail):
    with EvidenceWriter(tmp_path, "torn", worker="", deferred=True) as writer:
        writer.run_dir.mkdir()
        raw = b"{}\n" + tail
        writer.path.write_bytes(raw)
        writer.emit("note", text="next")
        with pytest.raises(OSError, match="unterminated"):
            writer.activate()
        assert not writer.active
        with pytest.raises(OSError, match="cannot continue"):
            writer.ledger_checkpoint()
        assert writer.path.read_bytes() == raw
        assert not (writer.run_dir / "manifest.json").exists()


@pytest.mark.parametrize("durability", ["step", "test"])
def test_flush_precedes_sync_for_failure_and_boundaries(tmp_path, monkeypatch, durability):
    with EvidenceWriter(tmp_path, "durable", worker="gw0", durability=durability) as writer:
        seen: list[bytes] = []
        with monkeypatch.context() as patch:
            patch.setattr(
                "testence.evidence.writer.os.fsync",
                lambda fd: seen.append(writer.path.read_bytes()),
            )
            ok = writer.emit("note", text="ok")
            assert writer.path.read_bytes() == wire(ok)
            expected = [wire(ok)] if durability == "step" else []
            assert seen == expected
            failed = writer.emit("note", ok=False)
            end = writer.emit("test.end", test="sample", status="failed")
            assert seen == [*expected, wire(ok) + wire(failed), wire(ok) + wire(failed) + wire(end)]


def test_deferred_manifest_cannot_be_rewritten_through_returned_events(tmp_path):
    with EvidenceWriter(tmp_path, "deferred", worker="", deferred=True) as writer:
        start = writer.emit("run.start")
        collection = writer.emit("collection.end", selected=1, cases=[{"case_id": "original"}])
        end = writer.emit("run.end", exit_code=1, run_status="failed")
        timestamp = end.ts
        raw = wire(start) + wire(collection) + wire(end)
        collection.payload["cases"][0]["case_id"] = "mutated"
        collection.payload["selected"] = 0
        end.payload.update(run_status="passed", exit_code=0)
        end.ts = "changed"
        writer.activate()
        assert writer.path.read_bytes() == raw
        manifest = json.loads((writer.run_dir / "manifest.json").read_bytes())
        assert manifest["selected"] == [{"case_id": "original"}]
        assert manifest["selected_count"] == 1
        assert manifest["completed_at"] == timestamp
        assert manifest["run_status"] == "failed" and manifest["exit_code"] == 1
        assert manifest["ledgers"] == [writer.ledger_checkpoint()]
