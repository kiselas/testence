"""An older consumer must see the same run identity as the manifest reader."""

import pytest

from testence.evidence import LedgerIntegrityError, reader
from testence.evidence.reconcile import reconcile_events
from testence.metrics import load_run
from tests.test_serial_ledger import _revise, _write
from tests.test_xdist_boundaries import damage, idle

CONFLICTS = ["private", "ordered ", "Ordered", "", None, 1, True, ["private"], {"private": 1}]
CODE = "run_alias_mismatch"


@pytest.mark.parametrize("index", [0, 1, 2, 3])
@pytest.mark.parametrize("alias", CONFLICTS)
def test_matching_manifest_cannot_hide_a_conflicting_alias(tmp_path, index, alias):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[index].update(run=alias))
    rows = reader.read_run_ledgers(root)
    assert damage(rows) == [(CODE, None)]
    (bad,) = [row for row in rows if row["seq"] == index + 1]
    assert bad["run"] == alias and bad["run_id"] == "ordered"
    (issue,) = [row for row in rows if row["kind"] == "ledger.damage"]
    assert issue["error"] == "run alias does not match run_id"
    assert issue["run"] == issue["run_id"] == "ordered"
    final = reconcile_events(rows)[-1]
    assert final["run_status"] == "incomplete"
    assert [error["code"] for error in final["integrity_errors"]] == [CODE]
    with pytest.raises(LedgerIntegrityError, match=CODE) as error:
        reader.read_serial_ledger(root)
    assert "private" not in str(error.value)


@pytest.mark.parametrize("index", [0, 1, 2, 3])
@pytest.mark.parametrize("read", [reader.read_run_ledgers, reader.read_serial_ledger])
@pytest.mark.parametrize("copy", [True, False])
def test_omitting_the_compatibility_alias_remains_supported(
    tmp_path, monkeypatch, index, read, copy
):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[index].pop("run"))
    if copy:
        adapt = reader._adapt_parsed_event
        monkeypatch.setattr(reader, "_adapt_parsed_event", lambda doc: adapt(doc.copy()))
    rows = read(root)
    assert not damage(rows)
    assert len(rows) == 4
    assert all(row["run"] == row["run_id"] == "ordered" for row in rows)


@pytest.mark.parametrize("index", [0, 1, 2, 3])
@pytest.mark.parametrize("read", [reader.read_run_ledgers, reader.read_pytest_shards])
def test_worker_alias_invalidates_complete_successful_run(tmp_path, index, read):
    root = idle(tmp_path, change=lambda rows: rows[index].update(run="private"))
    rows = read(root)
    assert damage(rows) == [(CODE, None)]
    assert [row["run_status"] for row in rows if row["kind"] == "run.end"] == ["passed", "passed"]
    final = load_run(root)[-1]
    assert final["run_status"] == "incomplete"
    assert [error["code"] for error in final["integrity_errors"]] == [CODE]
    assert "private" not in repr(final["integrity_errors"])


def test_one_alias_issue_per_run_preserves_independent_damage(tmp_path):
    root = _write(tmp_path)

    def revise(rows):
        for row in rows:
            row["run"] = "private"
        rows[2]["event_id"] = rows[1]["event_id"]

    _revise(root, revise)
    assert damage(reader.read_run_ledgers(root)) == [(CODE, None), ("duplicate_event_id", None)]


def test_existing_mixed_run_diagnosis_takes_precedence(tmp_path):
    root = _write(tmp_path)
    _revise(root, lambda rows: rows[1].update(run_id="other"))
    assert damage(reader.read_run_ledgers(root)) == [("mixed_run_ids", None)]
