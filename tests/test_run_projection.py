"""One validated projection for consumers that don't transform events."""

import pytest

from testence import ci
from testence.assurance import POLICY_DIGEST
from testence.evidence import EvidenceWriter, reconcile
from testence.export import LoadedRun
from testence.metrics import load_run


def test_controller_duration_survives_worker_failure(tmp_path):
    with EvidenceWriter(tmp_path, run_id="parallel", worker="") as controller:
        controller.emit("run.start")
        with EvidenceWriter(tmp_path, run_id="parallel", worker="gw0") as worker:
            worker.emit("run.start")
            worker.emit("run.end", run_status="failed", duration_ms=80, exit_code=1)
        controller.emit("run.end", run_status="passed", duration_ms=120, exit_code=0)

    run = ci._load_run(controller.run_dir, run_id="parallel")
    assert run.run_status == "failed" and run.duration_ms == 120
    assert run.events == load_run(controller.run_dir)
    assert run.events[-1]["exit_code"] == 1


@pytest.mark.parametrize(
    "defect", ["missing", "api", "dictionary", "aborted", "not_run", "damage", None]
)
def test_one_evaluation_per_attempt_preserves_assurance(tmp_path, monkeypatch, defect):
    test = "test_order.py::test_save"
    digest = "sha256:" + "1" * 64
    api_only = defect in (None, "damage")
    claim = "stored" if api_only else "visible"
    with EvidenceWriter(tmp_path, run_id="order", worker="") as w:
        w.emit("run.start")
        w.emit("collection.end", nodeids=[test])
        if defect != "not_run":
            w.bind_test(
                test, identity={"case_id": "save", "variant_id": "a", "attempt_id": "attempt-1"}
            )
            w.emit(
                "test.start",
                test=test,
                assertions=[
                    {"id": "a." + claim, "claim_id": claim, "oracle": "api" if api_only else "ui"}
                ],
                plan={"digest": digest},
                plan_digest=digest,
                test_digest=digest,
                policy_digest=POLICY_DIGEST,
            )
            if api_only or defect in ("dictionary", "api"):
                w.emit(
                    "assertion",
                    test=test,
                    claim_id=claim,
                    assertion_id="a." + claim,
                    oracle_kind="ui" if defect == "dictionary" else "api",
                    expected={"saved": True},
                    actual={"saved": True},
                    source="test_order.py:10",
                    outcome="passed",
                )
            if defect != "aborted":
                w.emit("test.end", test=test, status="passed", assurance="verified")
        w.emit("run.end", run_status="passed", exit_code=0)
    if defect == "damage":
        with (w.run_dir / "run.jsonl").open("ab") as f:
            f.write(b'{"kind":')
    seen = []
    evaluate = reconcile.evaluate_attempt

    def counted(events, terminal):
        seen.append(terminal["status"])
        return evaluate(events, terminal)

    monkeypatch.setattr(reconcile, "evaluate_attempt", counted)
    receipt = ci.evaluate_ci(run_dir=w.run_dir, run_id="order", test_exit=0)
    assert receipt["final_exit"] == (ci.QUALITY_FAILURE_EXIT if defect else 0)
    assert seen == [defect if defect in ("not_run", "aborted") else "passed"]
    run = LoadedRun.from_directory(w.run_dir)
    assert bool(run.integrity_errors) == (defect == "damage")
    assert len(run.tests) == 1 and (run.tests[0].assurance == "verified") == api_only
    if defect == "damage":
        assert "run has integrity errors" in receipt["quality"]["errors"]
    if defect in ("dictionary", "api"):
        assert "missing bound UI check step" in str(receipt["quality"]["errors"])


def test_missing_directory_retains_read_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="no such run directory"):
        LoadedRun.from_directory(tmp_path / "absent")
