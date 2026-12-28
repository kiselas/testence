"""Completed manifests are checked against the controller before reconciliation."""

import json

import pytest

from testence import evidence
from testence.evidence import reader
from testence.metrics import load_run
from tests.test_serial_ledger import _revise, _write


def _change(root, edit):
    path = root / "manifest.json"
    document = json.loads(path.read_bytes())
    edit(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def _reject(root, code):
    for read in (reader.read_run_ledgers, reader.read_pytest_shards):
        damage = [row for row in read(root) if row["kind"] == "ledger.damage"]
        assert [row["integrity_code"] for row in damage] == [code]
        assert "private" not in damage[0]["error"]
    assert load_run(root)[-1]["run_status"] == "incomplete"
    with pytest.raises(evidence.LedgerIntegrityError, match=code):
        evidence.read_serial_ledger(root)


@pytest.mark.parametrize("field", ["run_status", "exit_code", "completed_at"])
def test_complete_manifest_requires_all_completion_fields(tmp_path, field):
    root = _write(tmp_path)
    _change(root, lambda doc: doc.pop(field))
    _reject(root, "manifest_" + field)


@pytest.mark.parametrize(
    "field,value",
    [
        ("run_status", ""),
        ("run_status", "passed"),
        ("run_status", {"private": True}),
        ("exit_code", True),
        ("exit_code", 1.0),
        ("exit_code", "private"),
        ("exit_code", None),
        ("exit_code", 0),
        ("completed_at", "private"),
        ("completed_at", ["private"]),
        ("completed_at", "2026-02-30T12:00:00Z"),
        ("completed_at", "2026-01-03T08:03:00"),
        ("completed_at", "2026-01-03T08:03:00+24:00"),
        ("completed_at", "2000-01-01T12:00:00Z"),
    ],
)
def test_wrong_completion_does_not_certify_an_intact_digest(tmp_path, field, value):
    root = _write(tmp_path)
    _change(root, lambda doc: doc.update({field: value}))
    _reject(root, "manifest_" + field)


def test_absent_controller_end_with_a_recomputed_digest(tmp_path):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows.pop())
    _reject(root, "manifest_completion")


@pytest.mark.parametrize("field", ["run_status", "exit_code"])
def test_summary_cannot_invent_missing_controller_values(tmp_path, field):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[-1].pop(field))
    _reject(root, "manifest_" + field)


def _collection(tmp_path):
    cases = [
        dict(
            project_id="demo",
            case_id="meal",
            variant_id=variant,
            nodeid="same",
            title="sample title",
        )
        for variant in ("a", "b")
    ]
    with evidence.EvidenceWriter(tmp_path, worker="", project_id="demo") as writer:
        writer.emit("run.start")
        writer.emit("collection.end", selected=2, cases=cases, nodeids=["same", "same"])
        writer.remember_secret("sample title")
        writer.emit("run.end", run_status="failed", exit_code=1)
    return writer.run_dir


@pytest.mark.parametrize("value", [True, 2.0, "2", -1, 0, 3, None])
def test_selected_count_is_a_matching_integer(tmp_path, value):
    root = _collection(tmp_path)
    _change(root, lambda doc: doc.update(selected_count=value))
    _reject(root, "manifest_selected_count")


@pytest.mark.parametrize(
    "edit",
    [
        lambda doc: doc.pop("selected"),
        lambda doc: doc.update(selected="private"),
        lambda doc: doc["selected"].pop(),
        lambda doc: doc["selected"].reverse(),
        lambda doc: doc["selected"].__setitem__(1, None),
        lambda doc: doc["selected"][1].update(variant_id="a"),
        lambda doc: doc["selected"][1].pop("variant_id"),
        lambda doc: doc["selected"][1].update(case_id="private"),
        lambda doc: doc["selected"][1].update(project_id="private"),
        lambda doc: doc["selected"][1].update(nodeid="private"),
    ],
)
def test_selection_preserves_every_identity_under_same_label(tmp_path, edit):
    root = _collection(tmp_path)
    _change(root, edit)
    _reject(root, "manifest_selection")


def test_late_masking_preserves_variant_identity(tmp_path):
    root = _collection(tmp_path)
    doc = json.loads((root / "manifest.json").read_bytes())
    assert [case["title"] for case in doc["selected"]] == [evidence.REDACTED] * 2
    rows = evidence.read_serial_ledger(root)
    cases = next(row["cases"] for row in rows if row["kind"] == "collection.end")
    assert [case["variant_id"] for case in cases] == ["a", "b"]
    assert [case["title"] for case in cases] == ["sample title"] * 2
    _change(root, lambda doc: doc.pop("selected_count"))
    _reject(root, "manifest_selected_count")


def test_worker_summary_cannot_replace_the_controller(tmp_path):
    with evidence.EvidenceWriter(tmp_path, "shared", worker="") as controller:
        controller.emit("run.start")
        with evidence.EvidenceWriter(tmp_path, "shared", worker="gw0") as worker:
            worker.emit("collection.end", selected=1, cases=[{"nodeid": "worker case"}])
            worker.emit("run.end", run_status="failed", exit_code=1)
        controller.emit("run.end", run_status="passed", exit_code=0)
    root = controller.run_dir
    assert not any(row["kind"] == "ledger.damage" for row in reader.read_run_ledgers(root))
    _change(root, lambda doc: doc.update(run_status="failed", exit_code=1))
    codes = [
        row["integrity_code"]
        for row in reader.read_run_ledgers(root)
        if row["kind"] == "ledger.damage"
    ]
    assert codes == ["manifest_run_status", "manifest_exit_code"]


def test_node_only_inventory_and_nullable_exit_code_are_supported(tmp_path):
    with evidence.EvidenceWriter(tmp_path, worker="") as writer:
        writer.emit("run.start")
        writer.emit("collection.end", nodeids=["one", "two"], selected=2)
        writer.emit("run.end")
    assert reader.read_serial_ledger(writer.run_dir)[-1]["kind"] == "run.end"
