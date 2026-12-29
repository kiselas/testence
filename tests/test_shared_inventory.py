"""Shared worker collections must agree even if the final outcome total looks right."""

import pytest

from testence.evidence.reconcile import reconcile_events
from tests.test_reconcile_variants import NAME, attempt, case, collection, project


def shared(worker, *cases, total=2, mode="load"):
    return dict(collection(*cases, worker=worker), xdist_workers=total, xdist_dist=mode)


def issues(events):
    assert events[-1]["run_status"] == "incomplete"
    assert reconcile_events(events) == events
    return {entry["code"] for entry in events[-1]["integrity_errors"]}


@pytest.mark.parametrize("mode", ["load", "loadgroup", "loadscope", "loadfile", "worksteal"])
@pytest.mark.parametrize("reverse", [True, False])
def test_shared_order_is_collection_order_not_execution_order(mode, reverse):
    a, b = case("a"), case("b")
    first = shared("gw0", a, b, mode=mode)
    second = shared("gw1", dict(a, display_name="different"), b, mode=mode)
    left = [first, *attempt(b, "gw0", 1, repeat=True), *attempt(b, "gw0", 2, retries=1)]
    right = [second, *attempt(a, "gw1", 1)]
    events = project(*(right + left if reverse else left + right))
    end = events[-1]
    assert (end["run_status"], end["passed"], end["not_run"], end["reruns"]) == ("passed", 2, 0, 1)
    assert not end.get("integrity_errors")
    assert reconcile_events(events) == events


@pytest.mark.parametrize("fault", ["swap", "replace", "duplicate", "omit"])
def test_full_union_of_results_cannot_hide_a_worker_difference(fault):
    a, b, c = case("a"), case("b"), case("c")
    second = {"swap": [b, a], "replace": [a, c], "duplicate": [a, a], "omit": [a]}[fault]
    # Even the union of both obligations has a terminal for each occurrence.
    results = [*attempt(a, "gw0", 1), *attempt(b, "gw0", 2)]
    if fault == "replace":
        results.extend(attempt(c, "gw1", 1))
    if fault == "duplicate":
        results.extend(attempt(a, "gw1", 1))
    events = project(shared("gw0", a, b), shared("gw1", *second), *results)
    assert issues(events) == {"load_inventory"}
    assert events[-1]["not_run"] == 0
    assert events[-1]["passed"] == len(results) // 2


def test_conflicting_inventory_keeps_both_missing_variants_once():
    a, b, c = case("a"), case("b"), case("c")
    rows = project(shared("gw0", a, b), shared("gw1", a, c), *attempt(a, "gw0", 1))
    assert issues(rows) == {"load_inventory"}
    assert [r["variant_id"] for r in rows if r.get("status") == "not_run"] == ["b", "c"]


@pytest.mark.parametrize(
    "change,code",
    [
        ({"worker": "gw0"}, "load_worker"),
        ({"worker": "controller"}, "load_worker"),
        ({"worker": None}, "load_worker"),
        ({"xdist_workers": 3}, "load_count"),
        ({"xdist_workers": False}, "load_count"),
        ({"xdist_workers": 2.0}, "load_count"),
        ({"xdist_dist": "loadgroup"}, "load_mode"),
        ({"xdist_dist": None}, "load_mode"),
        ({"nodeids": ["different"]}, "load_selection"),
        ({"nodeids": []}, "load_selection"),
        ({"selected": True}, "load_selection"),
        ({"cases": []}, "load_selection"),
        ({"cases": [dict(case("1"), variant_id=1)]}, "load_identity"),
    ],
)
def test_incomplete_worker_cannot_borrow_a_valid_collection(change, code):
    row = case("1")
    other = shared("gw1", row)
    other.update(change)
    events = project(shared("gw0", row), other, *attempt(row, "gw0", 1))
    assert code in issues(events)
    assert events[-1]["passed"] == 1


@pytest.mark.parametrize("declared", [1, 3])
def test_declared_worker_count_must_match_even_when_every_case_passes(declared):
    row = case("a")
    events = project(
        shared("gw0", row, total=declared),
        shared("gw1", row, total=declared),
        *attempt(row, "gw0", 1),
    )
    assert issues(events) == {"load_workers"}
    assert events[-1]["not_run"] == 0


@pytest.mark.parametrize("reporter", ["controller", "gw2"])
def test_only_controller_crash_evidence_can_explain_an_extra_worker(reporter):
    a, b = case("a"), case("b")
    events = project(
        *(shared(w, a, b) for w in ("gw0", "gw1", "gw2")),
        *attempt(a, "gw1", 1),
        dict(kind="worker.crash", worker=reporter, crashed_worker="gw0"),
        *attempt(b, "gw2", 1),
    )
    if reporter == "controller":
        assert not events[-1].get("integrity_errors")
    else:
        assert issues(events) == {"load_workers"}
    assert (events[-1]["passed"], events[-1]["not_run"]) == (2, 0)


def test_controller_mode_survives_loss_of_every_worker_marker():
    row = case("a")
    rows = project(collection(row), *attempt(row, "gw0", 1))
    rows[0]["xdist_dist"] = "load"
    assert {"load_mode", "load_workers"} <= issues(reconcile_events(rows))


def test_unlisted_worker_result_cannot_contribute_under_a_valid_identity():
    row = case("a")
    rows = project(shared("gw0", row), shared("gw1", row), *attempt(row, "gw2", 1))
    assert issues(rows) == {"load_owner"}


@pytest.mark.parametrize("other", ["a", "extra"])
def test_extra_outcome_is_not_a_retry(other):
    row = case("a")
    rows = project(
        shared("gw0", row),
        shared("gw1", row),
        *attempt(row, "gw0", 1),
        *attempt(case(other), "gw1", 1),
    )
    assert issues(rows) == {"load_unexpected"}
    assert rows[-1]["passed"] == 2 and rows[-1]["reruns"] == 0


def test_unmarked_legacy_collection_does_not_impose_worker_protocol():
    events = project(dict(kind="collection.end", nodeids=[NAME]), *attempt(case("a"), "gw1", 1))
    assert events[-1]["run_status"] == "passed" and not events[-1].get("integrity_errors")
