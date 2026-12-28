"""One control cannot swap the source of a failed assertion between runs."""

import json
from copy import deepcopy

import pytest

from testence.ci import evaluate_ci
from testence.controls import evaluate_negative_proof
from testence.export import LoadedRun
from tests.test_comparison import replay
from tests.test_negative_proof import _CONTROL, _ledger

CONTROL = dict(name="drop-save", description="Lose saved item", claims=["save"])


def pair(root, first, second, *, failed=("result",), optional=(), workers=False):
    green = replay(
        root, "green", [("blue", dict(checks=first, failed=(), plan_id="orders"))], workers=workers
    )
    negative = replay(
        root,
        "negative",
        [("blue", dict(checks=second, failed=failed, optional=optional, plan_id="orders"))],
        workers=workers,
        control=CONTROL,
    )
    return LoadedRun.from_directory(green), LoadedRun.from_directory(negative)


def proof(green, negative):
    assert [t.assurance for t in green.tests] == ["verified"]
    assert [t.assurance for t in negative.tests] == ["violated"]
    report = evaluate_negative_proof(green, [negative])
    assert "private" not in json.dumps(report)
    (binding,) = report["variants"]["bindings"]
    return report["claims"]["save"], binding


@pytest.mark.parametrize("workers", [False, True])
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("ui", "api"),
        ("api", "ui"),
        ("ui", "network"),
        ("ui", "custom"),
        ("api", "custom"),
        ("custom", "api"),
    ],
)
def test_oracle_changed_under_the_same_digests(tmp_path, workers, before, after):
    green, negative = pair(tmp_path, {"result": before}, {"result": after}, workers=workers)
    claim, binding = proof(green, negative)
    assert claim["outcome"] == binding["outcome"] == "stale"
    assert binding["failed_assertion_ids"] == []
    assert "oracle kind" in claim["evidence"][0]["reason"]


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("replacement", ["ui", "api"])
def test_quality_receipt_rejects_a_substituted_ui_check(tmp_path, strict, replacement):
    green, negative = pair(tmp_path, {"result": "ui"}, {"result": replacement})
    receipt = evaluate_ci(
        run_dir=green.run_dir,
        run_id=green.run_id,
        test_exit=0,
        quality_mode="proven",
        require_variant_proof=strict,
        negative_runs=[negative.run_dir],
    )
    report = receipt["quality"]["negative_proof"]
    if replacement == "ui":
        assert receipt["final_exit"] == 0
        assert report["variants"]["bindings"][0]["failed_assertion_ids"] == ["result"]
    else:
        assert receipt["final_exit"] == 10
        assert report["counts"]["proven"] == report["variants"]["counts"]["proven"] == 0
        assert "no negative proof: save (stale)" in receipt["quality"]["errors"]


@pytest.mark.parametrize("oracle", ["ui", "api", "custom", "network"])
def test_another_failed_id_cannot_be_substituted_even_for_the_same_kind(tmp_path, oracle):
    green, negative = pair(tmp_path, {"original": oracle}, {"result": oracle})
    claim, binding = proof(green, negative)
    assert claim["outcome"] == binding["outcome"] == "stale"
    assert not binding["failed_assertion_ids"]


@pytest.mark.parametrize("optional", [(), ("record",)])
def test_only_independently_matching_required_failures_are_credited(tmp_path, optional):
    green, negative = pair(
        tmp_path,
        {"result": "ui", "record": "api"},
        {"result": "custom", "record": "api"},
        failed=("record", "result"),
        optional=optional,
    )
    claim, binding = proof(green, negative)
    assert claim["outcome"] == "proven"
    assert binding["outcome"] == ("wrong_reason" if optional else "proven")
    assert binding["failed_assertion_ids"] == ([] if optional else ["record"])


@pytest.mark.parametrize("field", ["variant_id", "case_id", "plan_id", "project_id"])
def test_a_single_candidate_for_a_different_binding_is_stale_for_the_claim_too(field):
    green = _ledger("green", control=None)
    negative = _ledger("negative", control=_CONTROL, failed=("shop.persisted",))
    events = deepcopy(negative.events)
    for event in events:
        if field == "plan_id" and event["kind"] == "test.start":
            event["plan"]["id"] = "other"
        elif field in event:
            event[field] = "other"
    report = evaluate_negative_proof(green, [LoadedRun.from_events(events)])
    claim = report["claims"]["shop.persisted"]
    assert claim["outcome"] == "stale"
    assert "variant changed" in claim["evidence"][0]["reason"]
    assert report["variants"]["counts"]["proven"] == 0


@pytest.mark.parametrize("swapped_first", [False, True])
def test_one_stale_run_cannot_add_ids_to_an_independent_proof(tmp_path, swapped_first):
    checks = {"result": "ui", "record": "api"}
    green, stale = pair(tmp_path, checks, {**checks, "result": "api"})
    valid = LoadedRun.from_directory(
        replay(
            tmp_path,
            "valid",
            [("blue", dict(checks=checks, failed=("record",), plan_id="orders"))],
            control=CONTROL,
        )
    )
    runs = [stale, valid] if swapped_first else [valid, stale]
    report = evaluate_negative_proof(green, runs)
    claim = report["claims"]["save"]
    assert claim["outcome"] == "proven"
    assert {e["run_id"]: e["outcome"] for e in claim["evidence"]} == {
        "negative": "stale",
        "valid": "proven",
    }
    assert report["variants"]["bindings"][0]["failed_assertion_ids"] == ["record"]
