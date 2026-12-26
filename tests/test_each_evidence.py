"""An xdist each worker owes its own copy of every selected item."""

from itertools import permutations

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from tests.test_reconcile_variants import attempt, case, collection, project


def test_real_xdist_each_records_the_dispatch_contract_and_detects_one_lost_copy(tmp_path):
    from testence.contracts import load_plan
    from testence.evidence.reader import read_run_ledgers
    from testence.ui_policy import ui_plan_errors
    from tests.test_variant_collection import inventory, run
    from tests.test_variant_collection import project as prepare

    prepare(tmp_path, inventory(range(1, 5)))
    code, output = run(tmp_path, "--dist", "each", workers=2)
    assert code == 0, output
    (root,) = (tmp_path / "runs").iterdir()
    events = read_run_ledgers(root)
    inventories = [e for e in events if e["kind"] == "collection.end"]
    assert len(inventories) == 2 and all(
        e["xdist_dist"] == "each" and e["xdist_workers"] == 2 for e in inventories
    )
    assert {e["xdist_dist"] for e in events if e["kind"] == "run.start"} == {"each"}
    final = reconcile_events(events)[-1]
    assert (
        final["run_status"] == "passed"
        and final["passed"] == 8
        and not final.get("integrity_errors")
    )
    lost = next(e for e in events if e["kind"] == "test.start" and e["worker"] == "gw1")
    changed = reconcile_events([e for e in events if e.get("proof_id") != lost["proof_id"]])
    assert changed[-1]["run_status"] == "incomplete" and changed[-1]["passed"] == 7
    (missing,) = [e for e in changed if e.get("status") == "not_run"]
    assert missing["worker"] == "gw1" and missing["variant_id"] == lost["variant_id"]
    incomplete = LoadedRun.from_events(
        reconcile_events([e for e in events if e.get("worker") != "gw1"])
    )
    assert incomplete.run_status == "incomplete" and len(incomplete.tests) == 4
    errors = ui_plan_errors(incomplete, load_plan(tmp_path / "plan.json"))
    assert "run: incomplete xdist each worker evidence (each_count)" in errors


def each(worker, *rows, workers=2):
    return dict(collection(*rows, worker=worker), xdist_dist="each", xdist_workers=workers)


def test_one_missing_copy_per_worker_even_when_the_variant_passes_elsewhere(tmp_path):
    a, b = case("a"), case("b")
    left = [each("gw0", a, b), *attempt(a, "gw0", 1)]
    right = [each("gw1", a, b), *attempt(b, "gw1", 1)]
    for first, second in permutations((left, right)):
        result = project(*first, *second)
        assert result[-1]["run_status"] == "incomplete"
        assert (result[-1]["passed"], result[-1]["not_run"]) == (2, 2)
        assert {(e["worker"], e["variant_id"]) for e in result if e.get("status") == "not_run"} == {
            ("gw0", "b"),
            ("gw1", "a"),
        }
        assert reconcile_events(result) == result
        view = LoadedRun.from_events(result, tmp_path)
        assert len(view.tests) == 4 and view.run_status == "incomplete"


def test_interrupted_retry_never_pays_for_a_second_or_foreign_copy():
    a, b = case("a"), case("b")
    first = [
        each("gw0", a, a, b),
        *attempt(a, "gw0", 1, repeat=True),
        *attempt(b, "gw0", 2),
    ]
    second = [each("gw1", a, a, b), *attempt(b, "gw1", 1)]
    for left, right in permutations((first, second)):
        result = project(*left, *right)
        assert result[-1]["run_status"] == "incomplete"
        assert result[-1]["not_run"] == 3
        assert [e["code"] for e in result[-1]["integrity_errors"]] == ["incomplete_retry"]
        missing = [e for e in result if e.get("status") == "not_run"]
        assert sorted((e["worker"], e["variant_id"]) for e in missing) == [
            ("gw0", "a"),
            ("gw1", "a"),
            ("gw1", "a"),
        ]
        assert reconcile_events(result) == result


def test_duplicate_of_one_worker_cannot_pay_for_a_missing_worker():
    row = case("a")
    events = project(
        each("gw0", row), each("gw1", row), *attempt(row, "gw0", 1), *attempt(row, "gw0", 2)
    )
    assert events[-1]["run_status"] == "incomplete" and events[-1]["not_run"] == 1
    assert [e["worker"] for e in events if e.get("status") == "not_run"] == ["gw1"]


def test_each_preserves_multiplicity_and_missing_ids_are_distinct(tmp_path):
    row = case("a")
    result = project(each("gw0", row, row), each("gw1", row, row))
    assert result[-1]["not_run"] == 4
    assert len({e["attempt_id"] for e in result if e.get("synthetic")}) == 4
    assert len(LoadedRun.from_events(result, tmp_path).tests) == 4


def test_retry_history_is_local_to_its_worker_and_cannot_replace_the_other_copy(tmp_path):
    row = case("a")
    result = project(
        each("gw0", row),
        each("gw1", row),
        *attempt(row, "gw0", 1, repeat=True),
        *attempt(row, "gw0", 2, retries=1),
    )
    assert (result[-1]["passed"], result[-1]["reruns"], result[-1]["not_run"]) == (1, 1, 1)
    view = LoadedRun.from_events(result, tmp_path)
    assert [(t.status, len(t.reruns)) for t in view.tests] == [("passed", 1), ("not_run", 0)]
    assert not view.integrity_errors


@pytest.mark.parametrize("cut", ["before-start", "during-attempt", "finished"])
def test_worker_repeat_boundaries_do_not_add_phantom_outcomes(cut):
    row = case("a")
    repeat = attempt(row, "gw0", 2, retries=1)
    result = project(
        each("gw0", row),
        each("gw1", row),
        *attempt(row, "gw0", 1, repeat=True),
        *attempt(row, "gw1", 1),
        *repeat[: {"before-start": 0, "during-attempt": 1, "finished": 2}[cut]],
    )
    end = result[-1]
    assert end["not_run"] == 0 and end["reruns"] == 1
    assert end["run_status"] == ("passed" if cut == "finished" else "incomplete")
    assert end["aborted"] == int(cut == "during-attempt")
    if cut == "during-attempt":
        assert [e["worker"] for e in result if e.get("status") == "aborted"] == ["gw0"]


@pytest.mark.parametrize("mode", ["load", "loadgroup", None])
def test_shared_and_historical_inventories_do_not_require_each_worker(mode):
    row = case("a")
    inventories = [collection(row, worker=w) for w in ("gw0", "gw1")]
    if mode:
        for inventory in inventories:
            inventory.update(xdist_dist=mode, xdist_workers=2)
    result = project(*inventories, *attempt(row, "gw0", 1))[-1]
    assert result["run_status"] == "passed" and result["not_run"] == 0
    assert not result.get("integrity_errors")


@pytest.mark.parametrize(
    "defect",
    [
        "lost",
        "wrong-count",
        "mixed",
        "unmarked",
        "duplicate",
        "bool",
        "no-id",
        "missing-case",
        "unexpected-worker",
    ],
)
def test_a_damaged_each_inventory_cannot_be_counted_as_a_shared_run(defect):
    row = case("a")
    inventories = [each("gw0", row), each("gw1", row)]
    attempts = [*attempt(row, "gw0", 1), *attempt(row, "gw1", 1)]
    if defect == "lost":
        inventories.pop()
        attempts = attempts[:2]
    elif defect == "wrong-count":
        inventories[1]["xdist_workers"] = 3
    elif defect == "mixed":
        inventories[1]["xdist_dist"] = "load"
    elif defect == "unmarked":
        del inventories[1]["xdist_dist"]
    elif defect == "duplicate":
        inventories.append(inventories[1].copy())
    elif defect == "bool":
        inventories[1]["xdist_workers"] = True
    elif defect == "no-id":
        del inventories[1]["worker"]
    elif defect == "missing-case":
        inventories[1]["cases"] = []
    elif defect == "unexpected-worker":
        attempts.extend(attempt(row, "gw2", 1))
    result = project(*inventories, *attempts)[-1]
    assert result["run_status"] == "incomplete"
    assert result["integrity_errors"]


def test_controller_does_not_allow_all_workers_to_lose_their_mode():
    row = case("a")
    raw = project(collection(row), *attempt(row, "gw0", 1))
    raw[0]["xdist_dist"] = "each"
    result = reconcile_events(raw)[-1]
    assert result["run_status"] == "incomplete" and result["integrity_errors"]
