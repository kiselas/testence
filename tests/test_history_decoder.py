"""Strict pack input, even when a decoder sees thousands of independent records."""

import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from testence.contracts.document import DocumentError, loads_document
from testence.evidence import EvidenceWriter
from testence.evidence.sanitize import REDACTED, RedactionPolicy, is_sensitive_key, sanitize
from testence.triage import history
from tests.test_pack import _bind_history


@pytest.mark.parametrize(
    "raw",
    [
        b'{"value":1e309}',
        b"[-2.0E+9999]",
        b"NaN",
        b"Infinity",
        b"-Infinity",
        b"\xef\xbb\xbf{}",
        b'"\xff"',
        b"{}{}",
        b'{"key":1,}',
        b'{"nested":[{"k":true,"k":false}]}',
    ],
)
def test_bad_input_never_leaks_into_next_document(raw):
    assert loads_document(b'{"a":1}') == {"a": 1}
    with pytest.raises(DocumentError):
        loads_document(raw)
    assert loads_document(b'{"a":-1.25e2}') == {"a": -125.0}


def test_escaped_duplicate_reports_first_repeated_key():
    with pytest.raises(DocumentError, match="duplicate JSON object key: 'name'"):
        loads_document(rb'{"name":1,"id":2,"\u006eame":3,"id":4}')


def test_bytes_budget_preserves_order_and_types():
    raw = ' {"п":1,"a":false,"b":1e100,"z":"1e9999"}\r\n'.encode()
    doc = loads_document(raw, max_bytes=len(raw))
    assert list(doc) == ["п", "a", "b", "z"]
    assert type(doc["п"]) is int and doc["a"] is False
    assert doc["b"] == 1e100 and doc["z"] == "1e9999"
    with pytest.raises(DocumentError, match="exceeds"):
        loads_document(raw, max_bytes=len(raw) - 1)


def test_parallel_readers_isolate_records_and_diagnostics():
    ready = Barrier(3, timeout=10)

    def read(index):
        ready.wait()
        raw = ('{"id":%d,"a":[]}' % index).encode()
        for _ in range(10):
            doc = loads_document(raw)
            assert doc == {"id": index, "a": []}
            doc["a"].append(index)
            with pytest.raises(DocumentError, match="duplicate JSON object key"):
                loads_document(b'{"a":1,"a":0}')
        return doc["id"]

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(read, range(3))) == [0, 1, 2]


@pytest.mark.parametrize("key", ["observation", "response", "action", "actual", "pattern"])
def test_fixed_history_fields_still_obey_the_project_policy(key):
    policy = RedactionPolicy.from_config({"keys": [key]})
    assert is_sensitive_key(key, policy)
    assert sanitize({key: "sensitive"}, policy=policy) == {key: REDACTED}
    assert sanitize({key: "ordinary"}) == {key: "ordinary"}


@pytest.mark.parametrize("bad", [b"1e400", b"-3e999", rb'{"a":1,"\u0061":2}'])
def test_bad_row_is_counted_even_outside_the_selected_proof(tmp_path, monkeypatch, bad):
    with EvidenceWriter(tmp_path, worker="gw1") as writer:
        _bind_history(writer)
        writer.emit("step.start", test="test_toggle", step="s1")
        writer.emit("step.end", test="test_toggle", step="s1", status="ok")
        writer.ledger_checkpoint()
        damaged = b'{"v":"testence/2","test":"other","kind":"oracle","actual":' + bad + b"}\n"
        raw = damaged + writer.path.read_bytes()
        checkpoint = {
            "path": writer.path.name,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        monkeypatch.setattr(writer, "ledger_checkpoint", lambda: checkpoint)
        original = Path.open

        def reader(path, mode="r", *args, **kwargs):
            if path == writer.path and mode == "rb":
                return io.BytesIO(raw)
            return original(path, mode, *args, **kwargs)

        monkeypatch.setattr(Path, "open", reader)
        text = history.execution_history(writer, "test_toggle", writer.context_for("test_toggle"))
    doc = loads_document(text.encode())
    assert doc["status"] == "partial"
    assert doc["omitted"] == {"invalid_records": 1, "events": 0, "source_prefix_bytes": 0}
    assert [r["event"]["kind"] for r in doc["events"]] == ["step.start", "step.end"]
    for row in doc["events"]:
        source = raw[row["offset"] : row["offset"] + row["bytes"]]
        assert hashlib.sha256(source).hexdigest() == row["sha256"]
