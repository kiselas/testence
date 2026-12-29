"""Review the two single-worker receipts, then isolate in-memory identity damage."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors


def inspect(root):
    (path,) = [x for x in (root / "runs").iterdir() if not x.name.endswith("-collection")]
    log = path / "run.jsonl"
    digest = hashlib.sha256(log.read_bytes()).hexdigest()
    plan = load_plan(root / "plan.json")
    events = read_raw_run(path)
    assert not any(e["kind"] == "ledger.damage" for e in events)
    (post,) = [e for e in events if e["kind"] == "api.request" and e["method"] == "POST"]
    rows = [e for e in events if e.get("proof_id") == post["proof_id"]]
    reads = [e for e in rows if e["kind"] == "api.request" and e["method"] == "GET"]
    assert [e["response"]["body"] for e in reads] == [{"stored": False}, {"stored": True}]
    assert reads[0]["seq"] < post["seq"] < reads[1]["seq"]
    assert [e["assertion_id"] for e in rows if e["kind"] == "assertion"] == [
        "a.visible",
        "a.stored",
    ]
    (terminal,) = [e for e in rows if e["kind"] == "test.end"]
    result = evaluate_attempt(rows, terminal)
    assert result["assurance"] == "unverified"
    assert result["observed_required_assertions"] == 1 and result["required_assertions"] == 2
    print(path.name, post["seq"], digest, result["assurance_reasons"])
    (reference,) = [
        e for e in events if e["kind"] == "test.start" and e["test"].endswith("[reference]")
    ]
    for damage in (
        (),
        ("attempt_id",),
        ("proof_id",),
        ("proof_id", "attempt_id"),
        ("test",),
        ("transfer",),
    ):
        # No writes to the ledger. Post-parse fault injection does not test the manifest.
        clone = [dict(e) for e in events]
        request = clone[events.index(post)]
        for field in damage:
            if field == "transfer":
                for key in (
                    "test",
                    "nodeid",
                    "case_id",
                    "variant_id",
                    "attempt_id",
                    "proof_id",
                    "attempt",
                    "parameters",
                ):
                    if key in request and key in reference:
                        request[key] = reference[key]
            else:
                request[field] = "unrelated"
        run = LoadedRun.from_events(clone, path)
        assert not run.integrity_errors
        tests = [(t.nodeid.split("[")[-1][:-1], t.status, t.assurance) for t in run.tests]
        errors = ui_plan_errors(run, plan)
        print(damage, tests, errors)
        if not damage:
            assert sorted(tests) == [
                ("reference", "passed", "verified"),
                ("repaired", "passed", "unverified"),
            ]
            assert (
                len(errors) == 1
                and "a.stored" in errors[0]
                and "between click and fresh read" in errors[0]
            )
    assert hashlib.sha256(log.read_bytes()).hexdigest() == digest


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for folder in sys.argv[1:]:
        inspect(Path(folder))
