"""Cross-check a complete pytest proof against its run and attempt, including folded retries."""

from copy import deepcopy

import pytest

from testence import ci
from testence.export import LoadedRun
from testence.identity import proof_id
from tests.test_assurance import _assertion, _events
from tests.test_reconcile_variants import attempt, case, collection, project


def recording(*, collected=True, plugin=True, outcome="passed"):
    rows = _events(_assertion(outcome))
    first = rows[0]
    common = {k: first[k] for k in ("v", "run", "run_id", "worker", "project_id")}
    selected = {k: first[k] for k in ("project_id", "case_id", "variant_id")}
    selected["nodeid"] = first["test"]
    if plugin:
        first.update(file="test_checkout.py", code="synthetic", markers=[], nodeid=first["test"])
    canonical = proof_id(
        common["run_id"], first["case_id"], first["variant_id"], first["attempt_id"]
    )
    for row in rows:
        row["proof_id"] = canonical
    inventory = dict(
        common, kind="collection.end", nodeids=[first["test"]], cases=[selected], selected=1
    )
    return [
        dict(common, kind="run.start"),
        *([inventory] if collected else []),
        *rows,
        dict(common, kind="run.end", run_status="passed", exit_code=0),
    ]


def assess(rows, monkeypatch):
    before = deepcopy(rows)
    view = LoadedRun.from_events(rows)
    assert rows == before
    monkeypatch.setattr(ci, "_load_run", lambda *a, **k: view)
    result = ci.evaluate_ci(run_dir=".", run_id=view.run_id, test_exit=0, quality_mode="assurance")
    return view, result


@pytest.mark.parametrize(
    "field", ["run_id", "case_id", "variant_id", "attempt_id", "opaque", "missing"]
)
@pytest.mark.parametrize("collected,plugin", [(True, False), (False, True), (True, True)])
def test_wrong_complete_proof_is_not_verified(monkeypatch, field, collected, plugin):
    rows = recording(collected=collected, plugin=plugin)
    start = next(e for e in rows if e["kind"] == "test.start")
    fields = {k: start[k] for k in ("run_id", "case_id", "variant_id", "attempt_id")}
    replacement = "synthetic-private"
    if field in fields:
        fields[field] = "wrong"
        replacement = proof_id(**fields)
    for row in rows:
        if "proof_id" in row:
            if field == "missing":
                del row["proof_id"]
            else:
                row["proof_id"] = replacement
    view, result = assess(rows, monkeypatch)
    (test,) = view.tests
    assert test.status == "passed"
    assert view.run_status == "incomplete" and "pytest_proof" in {
        e["code"] for e in view.integrity_errors
    }
    assert test.assurance == "unverified"
    assert "pytest proof ID does not match the recorded attempt" in test.assurance_reasons
    (terminal,) = [e for e in view.events if e["kind"] == "test.end"]
    assert terminal["required_assertions"] == 1 and terminal["observed_required_assertions"] == 0
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT
    assert "synthetic-private" not in repr(result["quality"]["errors"])


@pytest.mark.parametrize("outcome", ["passed", "failed"])
def test_correct_proof_preserves_assurance_and_execution(monkeypatch, outcome):
    view, result = assess(recording(outcome=outcome), monkeypatch)
    (test,) = view.tests
    assert not view.integrity_errors and view.run_status == test.status == "passed"
    assert test.assurance == ("verified" if outcome == "passed" else "violated")
    assert result["final_exit"] == (0 if outcome == "passed" else ci.QUALITY_FAILURE_EXIT)


def test_different_run_on_every_attempt_event_does_not_override_run_envelope(monkeypatch):
    rows = recording()
    for row in rows:
        if "proof_id" in row:
            row["run_id"] = row["run"] = "other"
            row["proof_id"] = proof_id(
                "other", row["case_id"], row["variant_id"], row["attempt_id"]
            )
    view, result = assess(rows, monkeypatch)
    assert "pytest_proof" in {e["code"] for e in view.integrity_errors}
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT


def test_a_successful_retry_does_not_erase_a_wrong_proof_from_the_previous_attempt():
    a = case("one")
    initial = attempt(a, "gw0", 1, repeat=True)
    final = attempt(a, "gw0", 2, retries=1)
    for row in initial:
        row["proof_id"] = final[0]["proof_id"]
    result = project(collection(a), *initial, *final)
    assert result[-1]["run_status"] == "incomplete" and result[-1]["reruns"] == 1
    assert "pytest_proof" in {e["code"] for e in result[-1]["integrity_errors"]}


def test_collected_direct_writer_keeps_its_own_identity(monkeypatch):
    rows = recording(plugin=False)
    for row in rows:
        if "proof_id" in row:
            row.update(proof_id="direct-producer", attempt_id="attempt-direct-1")
    view, result = assess(rows, monkeypatch)
    assert not view.integrity_errors and view.tests[0].assurance == "verified"
    assert result["final_exit"] == 0


def test_inventory_after_worker_result_still_requires_correct_proof(monkeypatch):
    rows = recording(plugin=False)
    rows.insert(-1, rows.pop(1))
    for row in rows:
        if "proof_id" in row:
            row["proof_id"] = "foreign"
    view, result = assess(rows, monkeypatch)
    assert "pytest_proof" in {e["code"] for e in view.integrity_errors}
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT


@pytest.mark.parametrize("status", ["skipped", "aborted", "not_run"])
def test_wrong_proof_never_promotes_an_inconclusive_outcome(monkeypatch, status):
    rows = recording()
    for row in rows:
        if "proof_id" in row:
            row["proof_id"] = "foreign"
        if row["kind"] == "test.end":
            row["status"] = status
    view, result = assess(rows, monkeypatch)
    (test,) = view.tests
    assert test.status == status and test.assurance == "inconclusive"
    assert "pytest_proof" in {e["code"] for e in view.integrity_errors}
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT
