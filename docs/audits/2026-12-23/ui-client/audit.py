"""Inject synthetic test client events into copies of two reviewed local trajectories."""

import argparse
import json
from collections import Counter
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors

CASES = (
    (
        511,
        "navigation",
        "public-menu.ru.core-134",
        "verified",
        4,
        "sha256:0bb2f5bbb159a368d1b1a12bad58e3de9ed51640e20da84772804e5f0c4ead46",
    ),
    (
        514,
        "academy-notifications",
        "training-admin.ru.core-342",
        "violated",
        26,
        "sha256:61a8115e6c27cadda8a71badc7e27a60c37c448393d16a16d7ce5f9070c11d92",
    ),
)


def insert(events, pos, method):
    source = events[pos - 1]
    row = {
        k: v
        for k, v in source.items()
        if k
        in (
            "attempt_id",
            "case_id",
            "claims",
            "issues",
            "nodeid",
            "parameters",
            "plan",
            "plan_digest",
            "policy_digest",
            "project_id",
            "proof_id",
            "requirements",
            "run",
            "run_id",
            "test",
            "test_digest",
            "ts",
            "v",
            "variant_id",
            "worker",
        )
    }
    row.update(
        kind="api.request",
        method=method,
        status=200,
        duration_ms=1,
        url="http://127.0.0.1:1/synthetic",
        request={},
        response={},
    )
    copy = [*events[:pos], row, *events[pos:]]
    return [{**e, "seq": i, "event_id": f"controller:{i}"} for i, e in enumerate(copy, 1)]


def check(root, require, number, name, case, assurance, observed, digest):
    plan = load_plan(root / "specs" / f"{name}.md")
    assert plan.digest == digest
    events = load_run(root / "runs" / f"nd058-{number}")
    assert all(
        e["seq"] == i and e["event_id"] == f"controller:{i}" for i, e in enumerate(events, 1)
    )

    def review(data):
        attempt = [e for e in data if e.get("case_id") == case]
        (end,) = (e for e in attempt if e["kind"] == "test.end")
        assert all(e["attempt_id"] == end["attempt_id"] for e in attempt)
        run = LoadedRun.from_events(data)
        assert not run.integrity_errors
        return evaluate_attempt(attempt, end), Counter(ui_plan_errors(run, plan))

    state, errors = review(events)
    assert state["assurance"] == assurance and state["observed_required_assertions"] == observed
    starts = {
        e["step"]: i
        for i, e in enumerate(events)
        if e["kind"] == "step.start" and e.get("case_id") == case
    }
    counts = Counter()
    for i, e in enumerate(events):
        if e["kind"] != "step.end" or e.get("case_id") != case or e["status"] != "ok":
            continue
        if not e.get("operation", {}).get("method", "").startswith("expect_"):
            continue
        start = starts[e["step"]]
        (aid,) = (r["assertion_id"] for r in events[start:i] if r["kind"] == "assertion")
        counts["checks"] += 1
        for pos in range(start + 1, i + 1):
            for method in ("GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", "UNKNOWN"):
                changed, findings = review(insert(events, pos, method))
                if method in ("GET", "HEAD", "OPTIONS"):
                    counts["reads"] += 1
                    assert changed == state and findings == errors
                else:
                    counts["writes_or_unknown"] += 1
                    caught = any(
                        "unexpected test API request" in r and aid in r
                        for r in changed["assurance_reasons"]
                    )
                    flagged = any("unexpected test API request" in msg for msg in findings - errors)
                    counts["attempt"] += caught
                    counts["review"] += flagged
                    counts["lost_proof"] += changed["observed_required_assertions"] == observed - 1
                    if require:
                        assert caught and flagged, (number, e["step"], pos)
                        assert changed["observed_required_assertions"] == observed - 1
                        assert changed["assurance"] != "verified"
    print(
        json.dumps({"case": case, "baseline": assurance, "baseline_errors": len(errors), **counts}),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--require", action="store_true")
    args = parser.parse_args()
    for args_case in CASES:
        check(args.root, args.require, *args_case)
