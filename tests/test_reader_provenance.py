"""Legacy provenance belongs to the reader, never to a physical /2 record."""

import json

import pytest

from testence import evidence
from testence.evidence import reader
from testence.export import LoadedRun
from testence.identity import adapt_event
from tests.test_serial_ledger import _revise, _write


def _damage(root):
    return [
        e["integrity_code"] for e in evidence.read_run_ledgers(root) if e["kind"] == "ledger.damage"
    ]


@pytest.mark.parametrize(
    "value", ["testence/1", "testence/2", False, None, {"private": 1}, ["private"]]
)
@pytest.mark.parametrize("manifest", [True, False])
def test_current_records_cannot_claim_legacy_origin(tmp_path, value, manifest):
    root = _write(tmp_path)

    def disguise(rows):
        for row in rows:
            row["source_schema"] = value

    _revise(root, disguise)
    if not manifest:
        (root / "manifest.json").unlink()

    for read in (
        evidence.read_run_ledgers,
        evidence.read_serial_ledger,
        reader.read_pytest_shards,
        LoadedRun.from_directory,
    ):
        with pytest.raises(
            evidence.LedgerIntegrityError, match=r"run\.jsonl: event 1: source_schema"
        ) as exc:
            read(root)
        assert "private" not in str(exc.value)
    with pytest.raises(ValueError, match="source_schema"):
        evidence.Event.parse((root / "run.jsonl").read_bytes().splitlines()[0].decode())


def test_rejected_emission_preserves_sequence_and_nested_metadata(tmp_path):
    writer = evidence.EvidenceWriter(tmp_path, run_id="reserved", worker="")
    try:
        writer.emit("run.start")
        with pytest.raises(ValueError, match="source_schema"):
            writer.emit("note", source_schema="testence/1")
        writer.emit("note", metadata={"source_schema": "other/1"})
        writer.emit("run.end", run_status="passed", exit_code=0)
    finally:
        writer.close()
    records = evidence.read_serial_ledger(writer.run_dir)
    assert [row["seq"] for row in records] == [1, 2, 3]
    assert records[1]["metadata"] == {"source_schema": "other/1"}


def test_only_genuine_legacy_runs_may_omit_manifest(tmp_path):
    line = json.dumps({"v": "testence/1", "run": "r", "seq": 1, "kind": "note", "extra": 42}) + "\n"
    path = tmp_path / "run.jsonl"
    path.write_bytes(line.encode())
    (row,) = evidence.read_run_ledgers(tmp_path)
    assert row["source_schema"] == "testence/1"
    assert row["assurance"] == "unverified"
    assert row["extra"] == 42
    again = adapt_event(row)
    assert again is not row and again == row

    event = evidence.Event("note", run="r", project_id="legacy")
    event.stamp(2)
    current = event.to_json() + "\n"
    for mixed in (line + current, current + line):
        path.write_bytes(mixed.encode())
        assert _damage(tmp_path) == ["missing_manifest"]


@pytest.mark.parametrize("key", ["project_id", "run_id"])
@pytest.mark.parametrize("value", [[], {"private": 1}, True, None])
def test_invalid_manifest_identifier_is_reported_as_damage(tmp_path, key, value):
    root = _write(tmp_path)
    path = root / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest[key] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _damage(root) == ["manifest_" + key]
    with pytest.raises(evidence.LedgerIntegrityError, match="manifest_" + key):
        evidence.read_serial_ledger(root)


@pytest.mark.parametrize("convert", [float, str, bool, lambda _: None, lambda _: -1])
def test_manifest_requires_integer_size_even_when_digest_matches(tmp_path, convert):
    root = _write(tmp_path)
    path = root / "manifest.json"
    manifest = json.loads(path.read_bytes())
    entry = manifest["ledgers"][0]
    entry["bytes"] = convert(entry["bytes"])
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _damage(root) == ["manifest_digest"]
    with pytest.raises(evidence.LedgerIntegrityError, match="manifest_digest"):
        evidence.read_serial_ledger(root)


@pytest.mark.parametrize(
    "bad",
    [
        b'{"v":["private"]}',
        b'{"v":{"private":1}}',
        b'{"v":"testence/1","seq":1e309}',
        b'{"v":"testence/2","source_schema":null}',
    ],
)
def test_bad_version_or_origin_names_worker_and_record(tmp_path, bad):
    root = _write(tmp_path, worker=True)
    path = root / "run-gw0.jsonl"
    with path.open("ab") as stream:
        stream.write(bad + b"\n")
    with pytest.raises(evidence.LedgerIntegrityError, match=r"run-gw0\.jsonl: event 2:") as exc:
        reader.read_pytest_shards(root)
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("key", ["project_id", "run_id", "event_id"])
@pytest.mark.parametrize("value", [1, True, 2.5, ["private"], {"private": 1}])
def test_id_is_not_coerced_or_exposed_in_diagnostics(tmp_path, key, value):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[1].update({key: value}))
    for read in (evidence.read_run_ledgers, reader.read_pytest_shards, evidence.read_serial_ledger):
        with pytest.raises(
            evidence.LedgerIntegrityError, match=f"event 2: .*{key} must be a string"
        ) as exc:
            read(root)
        assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    "encoded", [b'"x"', b'"2"', b"1e309", b"2.0", b"true", b"null", b"[1]", b'{"private":1}', None]
)
@pytest.mark.parametrize("remove_manifest", [False, True])
def test_bad_current_seq_fails_at_its_record_before_sort_or_damage(
    tmp_path, encoded, remove_manifest
):
    root = _write(tmp_path)
    path = root / "run.jsonl"
    lines = path.read_bytes().splitlines(keepends=True)
    assert b'"seq":2,' in lines[1]
    field = b'"seq":' + encoded + b"," if encoded is not None else b""
    lines[1] = lines[1].replace(b'"seq":2,', field, 1)
    path.write_bytes(b"".join(lines))
    if remove_manifest:
        (root / "manifest.json").unlink()
    for read in (evidence.read_run_ledgers, reader.read_pytest_shards, LoadedRun.from_directory):
        with pytest.raises(
            evidence.LedgerIntegrityError, match=r"run\.jsonl: event 2: .*seq must be an integer"
        ):
            read(root)


@pytest.mark.parametrize(
    "data,expected",
    [
        (b"", ["empty_ledger"]),
        (b" \r\n\t\n", ["empty_ledger"]),
        (b'{"v":"testence/2"', ["torn_tail"]),
        (b' \n{"private":', ["torn_tail", "empty_ledger"]),
    ],
)
def test_no_complete_records_cannot_establish_a_schema(tmp_path, data, expected):
    (tmp_path / "run.jsonl").write_bytes(data)
    assert _damage(tmp_path) == expected
    assert [row["integrity_code"] for row in reader.read_pytest_shards(tmp_path)] == expected
    with pytest.raises(evidence.LedgerIntegrityError):
        evidence.read_serial_ledger(tmp_path)
