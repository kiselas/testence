"""An unfinished worker cannot move its write into a neighbor's action window."""

import shutil

import pytest

from testence.ci import QUALITY_FAILURE_EXIT, evaluate_ci
from testence.contracts import PlanSpec, load_plan
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from testence.identity import proof_id
from testence.metrics import read_raw_run
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch
from tests.test_ui_attempt_writes import observed as observed
from tests.test_ui_policy import plan as document

parallel = pytest.mark.parametrize("observed", [2], indirect=True, scope="module")


def split(directory):
    events = read_raw_run(directory)
    normal, broken = [
        [e for e in events if e.get("test", "").endswith(f"[{name}]")]
        for name in ("normal", "substitute")
    ]
    post = next(e for e in broken if e["kind"] == "api.request" and e["method"] == "POST")
    return events, normal, broken, post


def start(rows):
    return next(e for e in rows if e["kind"] == "test.start")


@parallel
def test_missing_shard_is_not_an_api_violation(observed, tmp_path):
    directory, path = observed
    _, _, broken, _ = split(directory)
    lost = f"run-{start(broken)['worker']}.jsonl"
    copy = tmp_path / directory.name
    shutil.copytree(directory, copy, ignore=shutil.ignore_patterns(lost))
    run = LoadedRun.from_directory(copy)
    assert run.run_status == "incomplete"
    assert any(e["code"] == "manifest_shards" for e in run.integrity_errors)
    assert sorted(test.status for test in run.tests) == ["not_run", "passed"]
    receipt = evaluate_ci(run_dir=copy, run_id=copy.name, test_exit=0, ui_plan=path)
    assert receipt["final_exit"] == QUALITY_FAILURE_EXIT
    errors = receipt["quality"]["errors"]
    assert any("[substitute]: missing UI attempt start" in e and "ledger" in e for e in errors)
    assert not any("[normal]" in e or "API" in e for e in errors)


@parallel
@pytest.mark.parametrize("collision", [False, True])
def test_missing_start_respects_distinct_plans_with_shared_ids(observed, collision):
    directory, path = observed
    events, _, broken, _ = split(directory)
    source = start(broken)
    rows = [e for e in events if e.get("worker") != source["worker"]]
    run = LoadedRun.from_events(reconcile_events(rows))
    first = load_plan(path)
    second = PlanSpec.from_dict({**document(), "id": "other"})
    cases = next(e["cases"] for e in run.events if e["kind"] == "collection.end")
    sibling = next(c for c in cases if c["nodeid"] == source["nodeid"])
    cases.append(
        dict(
            sibling,
            nodeid=source["nodeid"] if collision else "different",
            plan={**sibling["plan"], "id": second.id, "digest": second.digest},
            plan_digest=second.digest,
        )
    )
    primary, other = ui_plan_errors_batch(run, [first, second])
    # Loss of the entire shard also invalidates the run for both plans.
    # Check that separately from attribution of individual missing attempts.
    assert primary[-1] == other[-1] == "run: inconsistent shared xdist collections (load_workers)"
    primary, other = primary[:-1], other[:-1]
    if collision:
        for errors in (primary, other):
            assert any("ambiguous UI plan" in e for e in errors)
            assert not any("[substitute]" in e for e in errors)
    else:
        assert len(primary) == 1 and "[substitute]: missing UI attempt start" in primary[0]
        assert other == ["save: missing approved UI scenario"]


@parallel
@pytest.mark.parametrize("fault", ["start", "proof"])
def test_worker_missing_start_cannot_charge_the_active_neighbor(observed, fault):
    directory, path = observed
    events, normal, broken, post = split(directory)
    post["proof_id"] = start(normal)["proof_id"]
    if fault == "start":
        broken.remove(start(broken))
    else:
        del start(broken)["proof_id"]
    # Preserve the sequence on each worker while placing the failed writer
    # right between the other worker's click and confirmation.
    edge = next(
        i + 1
        for i, e in enumerate(normal)
        if e["kind"] == "step.end" and e.get("operation", {}).get("method") == "click"
    )
    ordered = iter(normal[:edge] + broken + normal[edge:])
    rows = [next(ordered, None) if e.get("test") else e for e in events]
    run = LoadedRun.from_events(reconcile_events([e for e in rows if e is not None]))
    assert run.run_status == "incomplete"
    errors = ui_plan_errors(run, load_plan(path))
    assert not any("[normal]" in e for e in errors), errors
    assert any("test API write without a matching active worker" in e for e in errors)
    assert any("[substitute]" in e for e in errors)
    # Same case and assertion IDs, distinct approved plans. The conflicting
    # client binding must not put a failure on the healthy plan.
    first = load_plan(path)
    other = PlanSpec.from_dict({**document(), "id": "other"})
    for event in run.events:
        candidates = event["cases"] if event["kind"] == "collection.end" else [event]
        for row in candidates:
            if row.get("variant_id") == post["variant_id"] and "plan" in row:
                row["plan"] = {**row["plan"], "id": other.id, "digest": other.digest}
                row["plan_digest"] = other.digest
    run = LoadedRun.from_events(run.events)
    healthy, damaged = ui_plan_errors_batch(run, [first, other])
    assert not healthy, healthy
    assert any("test API write without a matching active worker" in e for e in damaged)
    for event in run.events:
        if event["kind"] == "collection.end":
            event["cases"] = 1
    # With no usable inventory the run is suspect. Do not assign a test.
    assert ui_plan_errors(run, first) == [
        "run contains a test API write with no verifiable collection binding"
    ]


@parallel
@pytest.mark.parametrize("fault", ["cut", "binding", "wrong-step", "complete-check"])
def test_interrupted_attempt_retains_the_original_failure(observed, fault):
    directory, path = observed
    events, _, broken, post = split(directory)
    source = start(broken)
    if fault != "binding":
        post["proof_id"] = source["proof_id"]
    if fault == "wrong-step":
        first = next(e for e in broken if e["kind"] == "step.start")
        first["test_digest"] = "other"
    last = next(e for e in broken if e["kind"] == "test.end") if fault == "complete-check" else post
    cut = broken.index(last) + (fault != "complete-check")
    removed = {id(e) for e in broken[cut:]}
    run = LoadedRun.from_events(reconcile_events([e for e in events if id(e) not in removed]))
    assert run.run_status == "incomplete"
    assert sorted(t.status for t in run.tests) == ["aborted", "passed"]
    errors = ui_plan_errors(run, load_plan(path))
    assert all("[substitute]" in e for e in errors)
    assert any("ended as aborted" in e for e in errors)
    assert any("different attempt" in e for e in errors) == (fault == "wrong-step")
    assert any("missing attempt end" in e for e in errors) == (fault != "wrong-step")
    assert any("write does not match" in e for e in errors) == (fault == "binding")
    assert any("unexpected test API request" in e for e in errors) == (fault == "complete-check")
    assert any("missing approved ui proof" in e for e in errors) == (fault != "complete-check")


@pytest.mark.parametrize("observed", [1], indirect=True, scope="module")
@pytest.mark.parametrize("timing", ["during-next", "between", "misbound", "setup"])
def test_late_write_from_folded_retry_is_not_lost(observed, timing):
    directory, path = observed
    raw, normal, _, _ = split(directory)
    rows = reconcile_events(raw)
    source = start(normal)
    prior = dict(
        source, attempt_id="attempt-controller-0", proof_id="earlier", event_id="earlier-start"
    )
    end = dict(prior, kind="test.end", event_id="earlier-end", status="failed", rerun=True)
    index = next(
        i
        for i, e in enumerate(rows)
        if e["kind"] == "test.start" and e["proof_id"] == source["proof_id"]
    )
    approved = load_plan(path)
    baseline = ui_plan_errors(LoadedRun.from_events(rows), approved)
    assert len(baseline) == 1 and "[substitute]" in baseline[0]
    request = next(e for e in normal if e["kind"] == "api.request" and e["method"] == "POST")
    post = dict(
        request, attempt_id=prior["attempt_id"], proof_id=prior["proof_id"], event_id="earlier-post"
    )
    rows[index:index] = [prior, end]
    if timing == "misbound":
        post["proof_id"] = source["proof_id"]
    rows.insert(index + {"during-next": 3, "between": 2, "misbound": 1, "setup": 1}[timing], post)
    inconsistent = LoadedRun.from_events(rows)
    assert any(r.proof_id == "earlier" for test in inconsistent.tests for r in test.reruns)
    expected = []
    if timing == "misbound":
        expected.append("save: test API write does not match the active UI attempt")
    elif timing != "setup":
        expected.append("save: test API write without a matching active worker attempt")
    assert ui_plan_errors(inconsistent, approved) == expected + baseline + [
        "run: inconsistent pytest retry evidence (retry_count)"
    ]

    # Keep the same late request and provide a coherent retry chain as a control.
    final = next(e for e in rows if e["kind"] == "test.end" and e["proof_id"] == source["proof_id"])
    final.update(retries=1, flaky=True)
    earlier = proof_id(
        source["run_id"], source["case_id"], source["variant_id"], prior["attempt_id"]
    )
    prior["proof_id"] = end["proof_id"] = earlier
    if timing != "misbound":
        post["proof_id"] = earlier
    run = LoadedRun.from_events(rows)
    assert not run.integrity_errors
    assert any(r.proof_id == earlier for test in run.tests for r in test.reruns)
    assert ui_plan_errors(run, approved) == expected + baseline


@pytest.mark.parametrize("observed", [1], indirect=True, scope="module")
def test_late_write_from_closed_attempt_does_not_name_the_next_test(observed):
    directory, path = observed
    events, normal, broken, post = split(directory)
    # A worker has moved to the next test when the old callback arrives.
    # Both variants have attempt-controller-1. Their complete identities differ.
    post["proof_id"] = start(broken)["proof_id"]
    previous = next(e for e in normal if e["kind"] == "api.request" and e["method"] == "DELETE")
    events.remove(previous)
    events.insert(events.index(post), previous)
    run = LoadedRun.from_events(reconcile_events(events))
    errors = ui_plan_errors(run, load_plan(path))
    assert any("test API write without a matching active worker" in e for e in errors), errors
    assert not any("write does not match the active UI attempt" in e for e in errors)
    assert any("[substitute] / a.visible: unexpected test API request" in e for e in errors)
