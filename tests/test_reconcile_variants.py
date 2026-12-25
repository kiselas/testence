"""A masked pytest name is not a unique test, retry or worker identifier."""

from copy import deepcopy

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from testence.identity import proof_id

NAME = "test_session_forms.py:<redacted>"


def case(variant, node=NAME):
    return dict(
        project_id="shop",
        case_id="save",
        variant_id=variant,
        nodeid=node,
        display_name=f"form-{variant}",
    )


def collection(*cases, worker="gw0"):
    return dict(
        kind="collection.end",
        worker=worker,
        cases=cases,
        selected=len(cases),
        nodeids=[c["nodeid"] for c in cases],
    )


def attempt(row, worker, number, *, repeat=False, retries=0):
    aid = f"attempt-{worker}-{number}"
    common = dict(
        row,
        worker=worker,
        test=row["nodeid"],
        attempt_id=aid,
        proof_id=proof_id("trial", "save", row["variant_id"], aid),
    )
    return [
        dict(common, kind="test.start"),
        dict(
            common,
            kind="test.end",
            status="failed" if repeat else "passed",
            **({"rerun": True} if repeat else {}),
            **({"retries": retries, "flaky": True} if retries else {}),
        ),
    ]


def project(*events):
    raw = [
        dict(kind="run.start", worker="controller"),
        *events,
        dict(kind="run.end", worker="controller", run_status="passed", exit_code=0),
    ]
    raw = [
        dict(e, v="testence/2", run="trial", run_id="trial", seq=i) for i, e in enumerate(raw, 1)
    ]
    before = deepcopy(raw)
    result = reconcile_events(raw)
    assert raw == before
    return result


def test_repeated_worker_inventories_do_not_merge_variants_or_multiply_missing_cases():
    a, b, c = map(case, ("a", "b", "c"))
    result = project(
        *(collection(a, b, c, worker=f"gw{i}") for i in range(4)), *attempt(b, "gw1", 1)
    )
    missing = [e for e in result if e.get("status") == "not_run"]
    assert {(e["variant_id"], e["display_name"]) for e in missing} == {
        ("a", "form-a"),
        ("c", "form-c"),
    }
    assert result[-1]["run_status"] == "incomplete"
    assert (result[-1]["passed"], result[-1]["not_run"]) == (1, 2)


def test_two_separate_tests_of_one_variant_both_count_when_absent():
    a, b = case("a", "one"), case("a", "two")
    result = project(collection(a, b))
    assert result[-1]["not_run"] == 2
    assert len({e["attempt_id"] for e in result if e.get("synthetic")}) == 2


def test_two_indistinguishable_selections_require_two_results_even_if_one_retries():
    a = case("a")
    events = [
        collection(a, a),
        *attempt(a, "gw0", 1, repeat=True),
        *attempt(a, "gw0", 2, retries=1),
    ]
    partial = project(*events)[-1]
    assert (partial["run_status"], partial["not_run"], partial["reruns"]) == ("incomplete", 1, 1)
    complete = project(*events, *attempt(a, "gw1", 1))[-1]
    assert (complete["run_status"], complete["passed"], complete["reruns"]) == ("passed", 2, 1)


def test_reordered_workers_and_retries_preserve_every_attempt():
    a, b = case("a"), case("b")
    first = attempt(a, "gw0", 1, repeat=True)
    second = attempt(a, "gw0", 2, retries=1)
    other = attempt(b, "gw1", 1)
    for order in (
        first + second + other,
        other + first + second,
        [first[0], other[0], first[1], second[0], other[1], second[1]],
    ):
        result = project(collection(a, b), *order)
        assert [
            e["status"] for e in result if e["kind"] == "test.end" and e["variant_id"] == "a"
        ] == ["failed", "passed"]
        assert (result[-1]["run_status"], result[-1]["passed"], result[-1]["reruns"]) == (
            "passed",
            2,
            1,
        )
        assert not result[-1].get("integrity_errors")


@pytest.mark.parametrize(
    "damage",
    [
        "no-repeat",
        "no-history",
        "wrong-count",
        "bool-count",
        "missing-proofs",
        "passed-rerun",
        "wrong-proof",
        "wrong-worker",
        "duplicate-end",
        "swapped-ends",
        "missing-start",
        "duplicate-start",
    ],
)
def test_a_neighbour_cannot_complete_a_damaged_attempt(damage):
    a, b = case("a"), case("b")
    first = attempt(a, "gw0", 1, repeat=True)
    second = attempt(a, "gw0", 2, retries=1)
    other = attempt(b, "gw1", 1)
    if damage == "no-repeat":
        second = []
    elif damage == "no-history":
        first = []
    elif damage == "wrong-count":
        second[-1]["retries"] = 2
    elif damage == "bool-count":
        second[-1]["retries"] = True
    elif damage == "missing-proofs":
        for boundary in second:
            del boundary["proof_id"]
    elif damage == "passed-rerun":
        first[-1]["status"] = "passed"
    elif damage == "wrong-proof":
        second[-1]["proof_id"] = other[-1]["proof_id"]
    elif damage == "wrong-worker":
        second[-1]["worker"] = "gw1"
    elif damage == "duplicate-end":
        second.append(dict(second[-1]))
    elif damage == "duplicate-start":
        second.insert(0, dict(second[0]))
    elif damage == "missing-start":
        second = second[1:]
    elif damage == "swapped-ends":
        first[1], second[1] = second[1], first[1]
    result = project(collection(a, b), *first, *other, *second)
    assert result[-1]["run_status"] == "incomplete"
    assert result[-1]["integrity_errors"]


def test_missing_terminal_on_repeat_counts_one_abort():
    a = case("a")
    result = project(collection(a), *attempt(a, "gw0", 1, repeat=True), attempt(a, "gw0", 2)[0])
    assert (result[-1]["aborted"], result[-1]["not_run"], result[-1]["reruns"]) == (1, 0, 1)
    assert result[-1]["run_status"] == "incomplete"


def test_synthesized_transitions_keep_the_last_timestamp_and_advance_the_sequence():
    a, b = case("a"), case("b")
    start = dict(attempt(a, "gw0", 1)[0], seq=91, ts="2026-01-02T03:04:05Z")
    raw = [dict(collection(a, b), seq=5, ts="2026-01-02T03:04:04Z"), start]
    added = reconcile_events(raw)[len(raw) :]
    assert [e["seq"] for e in added] == [92, 93, 94]
    assert {e["ts"] for e in added} == {start["ts"]}
    assert [(e["variant_id"], e["status"]) for e in added[:-1]] == [
        ("a", "aborted"),
        ("b", "not_run"),
    ]
    assert added[-1]["run_status"] == "incomplete"


def test_same_worker_id_and_nodeid_do_not_mask_a_changed_case():
    a = case("a")
    other = dict(a, case_id="other")
    result = project(collection(a, other), *attempt(a, "gw0", 1))
    assert [(e["case_id"], e["status"]) for e in result if e["kind"] == "test.end"] == [
        ("save", "passed"),
        ("other", "not_run"),
    ]


def test_legacy_selection_with_names_only_stays_readable():
    a = case("a")
    end = project(dict(kind="collection.end", nodeids=[NAME, "missing"]), *attempt(a, "gw0", 1))[-1]
    assert (end["passed"], end["not_run"]) == (1, 1)


@pytest.mark.parametrize("damage", [None, "project", "plan", "digest", "missing", "both-digests"])
def test_unconfigured_envelope_needs_the_same_declared_plan(damage):
    digest = "sha256:" + "a" * 64
    plan = dict(project_id="shop", id="shop.save", digest=digest)
    declared = dict(case("a"), plan=plan, plan_digest=digest)
    execution = dict(declared, project_id="unconfigured", plan=dict(plan))
    if damage == "project":
        execution["project_id"] = "other"
    elif damage == "plan":
        execution["plan"]["project_id"] = "other"
    elif damage == "digest":
        execution["plan"]["digest"] = "sha256:" + "b" * 64
    elif damage == "both-digests":
        execution["plan"]["digest"] = execution["plan_digest"] = "sha256:" + "b" * 64
    elif damage == "missing":
        del execution["plan"]
    result = project(collection(declared), *attempt(execution, "controller", 1))
    assert result[-1]["run_status"] == ("incomplete" if damage else "passed")
    assert result[-1]["not_run"] == int(damage is not None)
    assert [
        e["project_id"] for e in result if e["kind"] == "test.end" and not e.get("synthetic")
    ] == [execution["project_id"]]


@pytest.mark.parametrize("node", [NAME, "another.py::test_checkout"])
def test_report_keeps_separate_retry_chains_for_the_same_variant_on_one_worker(tmp_path, node):
    a, b = case("a"), case("a", node)
    events = project(
        collection(a, b),
        *attempt(a, "gw0", 1, repeat=True),
        *attempt(a, "gw0", 2, repeat=True),
        *attempt(a, "gw0", 3, retries=2),
        *attempt(b, "gw0", 4, repeat=True),
        *attempt(b, "gw0", 5, retries=1),
    )
    run = LoadedRun.from_events(events, tmp_path)
    assert run.run_status == "passed" and not run.integrity_errors
    assert [[r.attempt_id for r in t.reruns] for t in run.tests] == [
        ["attempt-gw0-1", "attempt-gw0-2"],
        ["attempt-gw0-4"],
    ]


def test_dangling_repeat_does_not_move_to_an_earlier_pass(tmp_path):
    a = case("a")
    events = project(collection(a, a), *attempt(a, "gw0", 1), *attempt(a, "gw0", 2, repeat=True))
    run = LoadedRun.from_events(events, tmp_path)
    assert run.run_status == "incomplete" and run.integrity_errors
    assert [t.status for t in run.tests] == ["passed", "failed"]
    assert not run.tests[0].reruns


def test_damaged_retry_cannot_travel_to_a_different_node_of_one_variant(tmp_path):
    a, b = case("a", "first"), case("a", "next")
    events = project(
        collection(a, b), *attempt(a, "gw0", 1, repeat=True), *attempt(b, "gw0", 2, retries=1)
    )
    run = LoadedRun.from_events(events, tmp_path)
    assert run.run_status == "incomplete" and run.integrity_errors
    assert not any(t.reruns for t in run.tests)
    assert {t.nodeid for t in run.tests if t.rerun} == {"first"}
