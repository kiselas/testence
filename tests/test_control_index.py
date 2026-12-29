"""Restrict UI indexing to candidate nodes without losing legacy writes."""

from typing import TypedDict

import pytest

from testence import controls
from testence.export import LoadedRun
from testence.export._model import Test as RecordedTest
from tests.test_comparison import replay
from tests.test_negative_oracles import CONTROL


class Coordinates(TypedDict):
    project_id: str
    case_id: str
    variant_id: str
    attempt_id: str


A = Coordinates(project_id="shop", case_id="save", variant_id="a", attempt_id="1")
B = Coordinates(project_id="shop", case_id="save", variant_id="b", attempt_id="1")


@pytest.mark.parametrize("workers", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_control_union_with_different_attempt_numbers(tmp_path, workers, reverse, monkeypatch):
    def ledger(name, broken=()):
        variants = [
            (
                v,
                dict(
                    checks={"result": "ui"},
                    plan_id="orders",
                    number="2" if broken else "1",
                    failed=("result",) if v in broken else (),
                ),
            )
            for v in ("a", "b", "c")
        ]
        return LoadedRun.from_directory(
            replay(tmp_path, name, variants, workers=workers, control=CONTROL if broken else None)
        )

    green = ledger("green")
    negatives = [ledger("one", ("a",)), ledger("two", ("b",))]
    if reverse:
        negatives.reverse()
    observed = {}
    original = controls._UIIndex._group

    def track(view):
        assert view.run.run_id not in observed
        result = original(view)
        observed[view.run.run_id] = set(result)
        return result

    monkeypatch.setattr(controls._UIIndex, "_group", track)
    report = controls.evaluate_negative_proof(green, negatives)
    assert observed == {
        "green": {("shop", "save", "a", "1"), ("shop", "save", "b", "1")},
        "one": {("shop", "save", "a", "2")},
        "two": {("shop", "save", "b", "2")},
    }
    assert report["claims"]["save"]["outcome"] == "proven"
    assert report["variants"]["counts"]["proven"] == 2
    assert report["variants"]["counts"]["stayed_green"] == 1


@pytest.mark.parametrize("kind", ["step.start", "step.end", "assertion", "api.request", "test.end"])
@pytest.mark.parametrize(
    "partial", [{}, {"case_id": "other"}, {"project_id": "shop", "variant_id": "other"}]
)
def test_partial_references_follow_the_active_short_name(kind, partial):
    selected = RecordedTest(name="short", nodeid="a", **A)
    unrelated = RecordedTest(name="short", nodeid="b", **B)
    first = dict(kind="test.start", test="short", worker="gw0", **A)
    second = dict(kind="test.start", test="short", worker="gw1", **B)
    early = dict(kind=kind, test="short", worker="gw0", seq=1, **partial)
    late = dict(kind=kind, test="short", worker="gw1", seq=2, **partial)
    exact = dict(kind=kind, test="short", worker="gw0", seq=3, **A)
    run = LoadedRun(tests=[selected, unrelated], events=[first, early, second, late, exact])
    assert controls._UIIndex(run, nodes={"a"})._group() == {
        ("shop", "save", "a", "1"): [first, early, exact]
    }
    assert controls._UIIndex(run, nodes={"b"})._group() == {
        ("shop", "save", "b", "1"): [second, late]
    }


@pytest.mark.parametrize("explicit", [False, True])
def test_unselected_start_can_mask_a_legacy_node_but_not_explicit_nodeid(explicit):
    legacy = RecordedTest(name="short", nodeid="short")
    start = dict(kind="test.start", test="short", **B)
    write = dict(kind="api.request", method="POST", test="short")
    if explicit:
        write["nodeid"] = "short"
    run = LoadedRun(tests=[legacy], events=[start, write])
    groups = controls._UIIndex(run, nodes={"short"})._group()
    assert groups == {"short": [write] if explicit else []}


@pytest.mark.parametrize("reverse", [False, True])
def test_identical_node_names_keep_both_attempts_separate(reverse):
    tests = [RecordedTest(name="short", nodeid="shared", **p) for p in (A, B)]
    if reverse:
        tests.reverse()
    starts = [dict(kind="test.start", test="short", **p) for p in (A, B)]
    writes = [dict(kind="api.request", test="short", method="PATCH", **p) for p in (A, B)]
    run = LoadedRun(tests=tests, events=[*starts, *writes])
    assert controls._UIIndex(run, nodes={"shared"})._group() == {
        ("shop", "save", "a", "1"): [starts[0], writes[0]],
        ("shop", "save", "b", "1"): [starts[1], writes[1]],
    }


@pytest.mark.parametrize(
    ("oracle", "mutation", "failed"),
    [("api", "", ("result",)), ("ui", "", ()), ("ui", "rerun", ("result",))],
)
def test_no_ui_index_for_ineligible_failures(tmp_path, monkeypatch, oracle, mutation, failed):
    def unexpected(view):
        pytest.fail("unexpected UI index")

    monkeypatch.setattr(controls._UIIndex, "_group", unexpected)
    common = dict(checks={"result": oracle}, plan_id="orders")
    green = LoadedRun.from_directory(replay(tmp_path, "green", [("a", dict(common, failed=()))]))
    negative = LoadedRun.from_directory(
        replay(
            tmp_path,
            "control",
            [("a", dict(common, failed=failed, mutation=mutation))],
            control=CONTROL,
        )
    )
    report = controls.evaluate_negative_proof(green, [negative])
    assert report["claims"]["save"]["outcome"] == (
        "inconclusive" if mutation else "proven" if failed else "stayed_green"
    )
