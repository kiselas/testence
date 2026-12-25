"""A quality failure should identify its own final event without printing parameters."""

import json
from copy import deepcopy

import pytest

from testence import _outcome_labels, ci
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors, ui_plan_errors_batch
from tests.test_reconcile_variants import NAME, attempt, case
from tests.test_ui_policy import plan


def fixture(worker="gw3", other="gw0", *, same=True, retry=False):
    a = case("synthetic-private")
    b = case("second", NAME if same else "test_other")
    rows = [dict(kind="run.start", worker="controller", project_id="shop")]
    if retry:
        rows.extend(attempt(a, worker, 1, repeat=True))
    rows.extend(attempt(a, worker, 1 + int(retry), retries=int(retry)))
    rows.extend(attempt(b, other, 1))
    rows.append(dict(kind="run.end", worker="controller", run_status="passed"))
    for i, e in enumerate(rows, 1):
        e.update(v="testence/2", run_id="trial", seq=i, event_id=f"{e['worker']}:{i}")
        if e["kind"] == "test.start":
            e.update(
                plan={"id": "shop.save", "digest": "changed"},
                parameters={"private": "synthetic-private"},
            )
    return LoadedRun.from_events(rows)


def review(monkeypatch, view, **kwargs):
    monkeypatch.setattr(ci, "_load_run", lambda *a, **k: view)
    return ci.evaluate_ci(run_dir=".", run_id="trial", test_exit=0, **kwargs)


def test_same_masked_name_has_distinct_locations_on_worker_and_controller(monkeypatch):
    view = fixture(other="controller")
    before = deepcopy(view.events)
    errors = review(monkeypatch, view)["quality"]["errors"]
    assert errors == [f"unverified proof: {NAME} [gw3:3], {NAME} [controller:5]"]
    assert "synthetic-private" not in repr(errors)
    assert view.events == before and all(t.nodeid == NAME for t in view.tests)


def test_unique_names_keep_the_original_messages(monkeypatch):
    view = fixture(same=False)
    assert review(monkeypatch, view)["quality"]["errors"] == [
        f"unverified proof: {NAME}, test_other"
    ]


def test_a_successful_neighbour_still_makes_the_failed_label_ambiguous(monkeypatch):
    view = fixture()
    view.tests[1].assurance = "verified"
    receipt = review(monkeypatch, view)
    assert receipt["final_exit"] == ci.QUALITY_FAILURE_EXIT
    assert receipt["quality"]["errors"] == [f"unverified proof: {NAME} [gw3:3]"]


def test_execution_failure_is_distinguished_without_changing_the_outcome(monkeypatch):
    view = fixture()
    view.tests[0].status = "failed"
    view.events[2]["status"] = "failed"
    result = review(monkeypatch, view)
    assert result["quality"]["errors"][0] == f"non-passing execution: {NAME} [gw3:3]"
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT


def test_flaky_error_points_to_the_final_and_keeps_raw_flaky_inventory(monkeypatch):
    view = fixture(retry=True)
    quality = review(monkeypatch, view, flaky="fail")["quality"]
    assert quality["flaky"] == [NAME]
    assert quality["errors"][0] == f"flaky: passed only after a rerun: {NAME} [gw3:5]"
    assert "gw3:3" not in repr(quality["errors"])
    assert view.tests[0].reruns[0].status == "failed"


def test_repeated_plan_checks_rebuild_locations_after_mutation(tmp_path, monkeypatch):
    view = fixture()
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()), encoding="utf-8")
    approved = load_plan(path)
    errors = ui_plan_errors(view, approved)
    assert errors == [
        f"{NAME} [{ref}]: missing or changed approved UI plan" for ref in ("gw3:3", "gw0:5")
    ]
    assert ui_plan_errors_batch(view, [approved] * 3) == [errors] * 3
    assert review(monkeypatch, view, ui_plan=path)["quality"]["errors"][-2:] == errors
    view.events[2]["seq"] = 0
    assert ui_plan_errors(view, approved) == [
        f"{NAME}: missing or changed approved UI plan",
        errors[1],
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"seq": True},
        {"seq": 0},
        {"seq": 2**63},
        {"seq": "3"},
        {"event_id": "synthetic-private"},
        {"synthetic": True},
        {"source_schema": "testence/1"},
        {"v": "testence/1"},
        {"worker": "synthetic-private", "event_id": "synthetic-private:3"},
        {"worker": "gw０", "event_id": "gw０:3"},
        {"worker": "gw0", "event_id": "gw0:3"},
        {"proof_id": "wrong"},
        {"case_id": "wrong"},
        {"variant_id": "other"},
        {"project_id": "wrong"},
        {"run_id": "wrong"},
        {"attempt_id": "wrong"},
        {"nodeid": "synthetic-private"},
        {"rerun": True},
    ],
)
def test_bad_event_never_produces_a_reference_or_exposes_a_value(monkeypatch, change):
    view = fixture()
    view.events[2].update(change)
    assert review(monkeypatch, view)["quality"]["errors"] == [
        f"unverified proof: {NAME}, {NAME} [gw0:5]"
    ]


@pytest.mark.parametrize(
    "copy",
    [
        {},
        {"kind": "note"},
        {"kind": "note", "event_id": "broken"},
        {"kind": "note", "seq": 7},
        {"seq": 7, "event_id": "gw3:7"},
        {"seq": 7, "event_id": "gw3:7", "proof_id": "other"},
        {"seq": 7, "event_id": "gw3:7", "kind": "test.start"},
        {"seq": 7, "event_id": "gw3:7", "variant_id": "other"},
    ],
)
def test_duplicate_coordinates_or_terminals_are_not_links(monkeypatch, copy):
    view = fixture()
    view.events.insert(1, dict(view.events[2], **copy))
    assert review(monkeypatch, view)["quality"]["errors"] == [
        f"unverified proof: {NAME}, {NAME} [gw0:5]"
    ]


@pytest.mark.parametrize(
    "kind",
    [
        "missing-start",
        "changed-start",
        "wrong-worker",
        "old-format",
        "missing-proof",
        "partial-identity",
    ],
)
def test_incomplete_or_disputed_attempt_is_not_a_location(monkeypatch, kind):
    view = fixture()
    if kind == "missing-start":
        view.events.pop(1)
    elif kind == "changed-start":
        view.events[1]["proof_id"] = "other"
    elif kind == "wrong-worker":
        view.events[1]["worker"] = "gw1"
    elif kind == "old-format":
        view.events[1]["source_schema"] = "testence/1"
    elif kind == "missing-proof":
        view.tests[0].proof_id = "unknown"
    elif kind == "partial-identity":
        view.tests[0].variant_id = ""
        view.events[1]["variant_id"] = view.events[2]["variant_id"] = ""
    assert review(monkeypatch, view)["quality"]["errors"] == [
        f"unverified proof: {NAME}, {NAME} [gw0:5]"
    ]


def test_success_does_not_read_events_for_diagnostics(monkeypatch):
    view = fixture()
    for test in view.tests:
        test.assurance = "verified"

    class Counted(list):
        reads = 0

        def __iter__(self):
            self.reads += 1
            return super().__iter__()

    view.events = Counted(view.events)
    before = review(monkeypatch, view)
    assert before["final_exit"] == 0 and not before["quality"]["errors"]
    # run_control scans for the controller regardless of quality diagnostics.
    assert view.events.reads <= 1


@pytest.mark.parametrize("cut", ["aborted", "not_run"])
def test_synthetic_outcome_never_points_to_a_real_event(monkeypatch, cut):
    a, b = case("miss"), case("other")
    events = [
        dict(kind="run.start", worker="controller", project_id="shop"),
        dict(kind="collection.end", worker="gw0", nodeids=[NAME, NAME], cases=[a, b]),
        *attempt(b, "gw0", 1),
        *([attempt(a, "gw1", 1)[0]] if cut == "aborted" else []),
        dict(kind="run.end", worker="controller", run_status="passed"),
    ]
    for i, e in enumerate(events, 1):
        e.update(v="testence/2", run_id="trial", seq=i, event_id=f"{e['worker']}:{i}")
    view = LoadedRun.from_events(events)
    assert [t.status for t in view.tests] == ["passed", cut]
    errors = review(monkeypatch, view)["quality"]["errors"]
    assert f"non-passing execution: {NAME}" in errors
    assert f"unverified proof: {NAME} [gw0:4], {NAME}" in errors
    assert "reconcile:" not in repr(errors)


@pytest.mark.parametrize("plan_first", [False, True])
def test_reviewed_plan_can_request_verified_neighbours_once(tmp_path, monkeypatch, plan_first):
    view = fixture()
    view.tests[1].assurance = view.events[4]["assurance"] = "verified"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()), encoding="utf-8")
    calls = []
    original = _outcome_labels._reference

    def track(start, end, test, run_id):
        calls.append(end["event_id"])
        return original(start, end, test, run_id)

    monkeypatch.setattr(_outcome_labels, "_reference", track)
    labels = _outcome_labels.OutcomeLabels(view)
    first, second = view.tests
    if plan_first:
        assert labels(second) == f"{NAME} [gw0:5]"
    assert labels(first) == labels(first) == f"{NAME} [gw3:3]"
    if not plan_first:
        assert calls == ["gw3:3"]
    assert labels(second) == labels(second) == f"{NAME} [gw0:5]"
    assert sorted(calls) == ["gw0:5", "gw3:3"]
    calls.clear()
    result = review(monkeypatch, view, ui_plan=path)
    assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT
    assert result["quality"]["errors"] == [
        f"unverified proof: {NAME} [gw3:3]",
        f"{NAME} [gw3:3]: missing or changed approved UI plan",
        f"{NAME} [gw0:5]: missing or changed approved UI plan",
    ]
    assert sorted(calls) == ["gw0:5", "gw3:3"]


@pytest.mark.parametrize("before", [False, True])
@pytest.mark.parametrize(
    ("note", "keep"),
    [
        ({"worker": "gw3", "seq": 2, "event_id": "unknown"}, False),
        ({"worker": [], "seq": 9, "event_id": "gw3:2"}, False),
        ({"worker": "gw3", "seq": 3, "event_id": {}}, False),
        ({"worker": [], "seq": [], "event_id": "gw3:3"}, False),
        ({"worker": "gw0", "seq": 2, "event_id": "gw0:2"}, True),
        ({"worker": "gw3", "seq": 3.0, "event_id": []}, True),
        ({"worker": {}, "seq": 2, "event_id": []}, True),
    ],
)
def test_collisions_check_both_coordinates_even_outside_attempt(monkeypatch, before, note, keep):
    view = fixture()
    view.tests[1].assurance = view.events[4]["assurance"] = "verified"
    view.events.insert(0 if before else len(view.events), dict(kind="note", **note))
    suffix = " [gw3:3]" if keep else ""
    assert review(monkeypatch, view)["quality"]["errors"] == [f"unverified proof: {NAME}{suffix}"]


@pytest.mark.parametrize("plan_only", [True, False])
@pytest.mark.parametrize("conflict", [True, False])
def test_one_address_lookup_for_local_and_reviewed_failures(
    tmp_path, monkeypatch, plan_only, conflict
):
    view = fixture()
    view.tests[1].assurance = view.events[4]["assurance"] = "verified"
    if conflict:
        # A note claims one coordinate by ID and the other by worker/sequence.
        view.events.append(dict(kind="note", event_id="gw0:5", worker="gw3", seq=2))
    suffix = ["", ""] if conflict else [" [gw3:3]", " [gw0:5]"]
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()), encoding="utf-8")
    errors = [f"{NAME}{s}: missing or changed approved UI plan" for s in suffix]
    calls = []
    original = _outcome_labels.OutcomeLabels._count_addresses

    def track(self, numbers, frequency):
        calls.append(set(frequency))
        return original(self, numbers, frequency)

    monkeypatch.setattr(_outcome_labels.OutcomeLabels, "_count_addresses", track)
    if plan_only:
        assert ui_plan_errors_batch(view, [load_plan(path)] * 4) == [errors] * 4
    else:
        result = review(monkeypatch, view, ui_plan=path)
        assert result["final_exit"] == ci.QUALITY_FAILURE_EXIT
        assert result["quality"]["errors"] == [f"unverified proof: {NAME}{suffix[0]}", *errors]
    assert calls == [{"gw3:2", "gw3:3", "gw0:4", "gw0:5"}]


def test_review_does_not_resolve_verified_neighbours_outside_the_plan(tmp_path, monkeypatch):
    view = fixture()
    for test, event in zip(view.tests, view.events[2:5:2], strict=True):
        test.assurance = event["assurance"] = "verified"
    view.tests[1].plan_id = "other"
    view.events[3]["plan"]["id"] = "other"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()), encoding="utf-8")
    calls = []
    original = _outcome_labels._reference

    def track(start, end, test, run_id):
        calls.append(end["event_id"])
        return original(start, end, test, run_id)

    monkeypatch.setattr(_outcome_labels, "_reference", track)
    assert review(monkeypatch, view, ui_plan=path)["quality"]["errors"] == [
        f"{NAME} [gw3:3]: missing or changed approved UI plan"
    ]
    assert calls == ["gw3:3"]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("mixed", [False, True])
def test_distinct_proofs_cannot_share_one_attempt_address(tmp_path, monkeypatch, reverse, mixed):
    view = fixture(other="gw3")
    first, second = view.tests
    assert first.attempt_id == second.attempt_id and first.proof_id != second.proof_id
    second.variant_id = view.events[3]["variant_id"] = view.events[4]["variant_id"] = (
        first.variant_id
    )
    if mixed:
        second.assurance = view.events[4]["assurance"] = "verified"
    if reverse:
        view.tests.reverse()
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()), encoding="utf-8")
    receipt = review(monkeypatch, view, ui_plan=path)
    assert receipt["final_exit"] == ci.QUALITY_FAILURE_EXIT
    assert receipt["quality"]["errors"] == [
        "unverified proof: " + (NAME if mixed else f"{NAME}, {NAME}"),
        *[f"{NAME}: missing or changed approved UI plan"] * 2,
    ]


def test_same_worker_and_attempt_number_across_variants_remain_distinct(monkeypatch):
    view = fixture(other="gw3")
    assert view.tests[0].variant_id != view.tests[1].variant_id
    assert review(monkeypatch, view)["quality"]["errors"] == [
        f"unverified proof: {NAME} [gw3:3], {NAME} [gw3:5]"
    ]
