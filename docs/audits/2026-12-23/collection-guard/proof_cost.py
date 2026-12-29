"""Time the projection and approval of valid pytest records, including failed checks."""

import argparse
from pathlib import Path
from unittest.mock import patch

from label_cost import measure, sample
from quality_cost import module, replicated

from testence import ci, ui_policy
from testence.evidence import reconcile
from testence.export import LoadedRun, _model


def version(path):
    # Use the archived evaluator with the archived reconciliation function.
    previous = module(path / "evidence/reconcile.py")
    previous.evaluate_attempt = module(path / "assurance.py").evaluate_attempt
    return previous.reconcile_events, module(path / "ui_policy.py").review_ui_plans


def build(implementation, events, path):
    with patch.object(_model, "reconcile_events", implementation[0]):
        return LoadedRun.from_events(events, path)


def review(implementation, view, plan):
    with (
        patch.object(ci, "_load_run", lambda *args, **kwargs: view),
        patch.object(ui_policy, "review_ui_plans", implementation[1]),
    ):
        return ci.evaluate_ci(
            run_dir=view.run_dir,
            run_id=view.run_id,
            test_exit=0,
            quality_mode="assurance",
            ui_plan=plan,
        )


def benchmark(root, baseline, pairs):
    versions = [version(baseline), (reconcile.reconcile_events, ui_policy.review_ui_plans)]
    clean = replicated(root)
    plan = root / "plan.json"
    for count in (0, 2):
        view, _ = sample(clean, count)
        projection = [lambda impl=impl: build(impl, view.events, view.run_dir) for impl in versions]
        earlier = projection[0]()
        current = projection[1]()
        assert current == earlier == view
        print("projection", count, end=" ", flush=True)
        measure(projection, pairs)
        evaluation = [lambda impl=impl: review(impl, view, plan) for impl in versions]
        expected = evaluation[0]()
        assert expected == evaluation[1]() and expected["final_exit"] == (10 if count else 0)
        print("approval", count, end=" ", flush=True)
        measure(evaluation, pairs)
    # A full permutation keeps the sets, counts and declarations identical.
    # Check that all identities are now rejected, including when there is no
    # inventory in this in-memory projection of recorded pytest attempts.
    keys = [t.proof_id for t in clean.tests]
    rotated = dict(zip(keys, keys[1:] + keys[:1], strict=True))
    events = [
        e | {"proof_id": rotated[e["proof_id"]]} if e.get("proof_id") in rotated else e
        for e in clean.events
    ]
    old, new = [build(v, events, clean.run_dir) for v in versions]
    assert len(old.tests) == len(new.tests) == 1000
    assert all(t.status == "passed" for t in new.tests)
    assert all(t.assurance == "verified" for t in old.tests)
    assert all(t.assurance == "unverified" for t in new.tests)
    assert len(new.integrity_errors) == 1000
    assert {e["code"] for e in new.integrity_errors} == {"pytest_proof"}
    for requested in (None, plan):
        before = review(versions[0], old, requested)
        after = review(versions[1], new, requested)
        assert before["final_exit"] == 0 and after["final_exit"] == 10
        print(
            "permutation",
            bool(requested),
            len(new.tests),
            before["final_exit"],
            after["final_exit"],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("green", type=Path)
    parser.add_argument("--pairs", type=int, default=16)
    args = parser.parse_args()
    benchmark(args.green, args.baseline, args.pairs)
