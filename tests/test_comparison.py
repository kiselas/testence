"""Two red replays may have reached different bound assertions."""

import json

import pytest

from testence.assurance import POLICY_DIGEST
from testence.cli import main
from testence.comparison import ComparisonError, compare_runs
from testence.evidence.writer import EvidenceWriter
from testence.identity import proof_id

DIGEST = "sha256:" + "a" * 64
CHECKS = {"seed": "custom", "screen": "ui", "record": "api", "keyboard": "custom"}


def replay(root, name, variants, *, project="shop", control=None, workers=False):
    with EvidenceWriter(root, name, worker="", project_id=project) as w:
        w.emit("run.start", control=control)
        failed = False
        for i, (variant, options) in enumerate(variants):
            if workers:
                with EvidenceWriter(root, name, worker=f"gw{i}", project_id=project) as shard:
                    shard.emit("run.start")
                    failed |= attempt(shard, variant, **options)
                    shard.emit("run.end", run_status="failed" if failed else "passed")
            else:
                failed |= attempt(w, variant, **options)
        w.emit("run.end", run_status="failed" if failed else "passed", exit_code=int(failed))
    return w.run_dir


def attempt(
    w,
    variant,
    *,
    failed=("keyboard",),
    omit=(),
    optional=(),
    checks=CHECKS,
    expected=None,
    mutation="",
    number="1",
    digest=DIGEST,
    plan_id=None,
    order=None,
    pytest_node=None,
):
    test = pytest_node or f"test_save[{variant}]"
    identity = dict(
        case_id="save",
        variant_id=variant,
        attempt_id=number,
        proof_id=f"{w.run_id}-{variant}-{number}",
    )
    if pytest_node is not None:
        attempt_id = f"attempt-{w.worker or 'controller'}-{number}"
        identity.update(
            nodeid=pytest_node,
            attempt_id=attempt_id,
            proof_id=proof_id(w.run_id, "save", variant, attempt_id),
        )
    specs = [
        dict(id=k, claim_id="save", oracle=v, required=k not in optional) for k, v in checks.items()
    ]
    if mutation == "duplicate declaration":
        specs.append(specs[-1])
    w.bind_test(
        test,
        identity=identity,
        plan={"digest": digest, **({"id": plan_id} if plan_id else {})},
        claims=["save"],
        assertions=specs,
        plan_digest=digest,
        test_digest=DIGEST,
        policy_digest=POLICY_DIGEST,
    )
    w.emit("test.start", test)
    if mutation.startswith("earlier"):
        for step in ("private-inner", "private-outer"):
            w.emit("step.start", test, step=step, target="private-target")
        for step in ("private-outer", "private-inner"):
            extra = {"proof_id": "private-proof"} if mutation == "earlier foreign" else {}
            w.emit("step.end", test, step=step, status="fail", error="private-error", **extra)
    for aid in order or checks:
        if aid in omit:
            continue
        oracle = checks[aid]
        ui = oracle == "ui" and mutation != "fake ui"
        op = dict(
            method="expect_text",
            engine_type="synthetic",
            producer="testence.dsl.steps.Actions.expect_text",
        )
        if ui:
            w.emit(
                "step.start",
                test,
                step="visible",
                target="message",
                **({} if mutation == "unknown flags" else {"weakenings": []}),
                operation={**op, "dispatch": "not_called"},
            )
        bad = aid in failed
        data = dict(
            claim_id="save",
            assertion_id=aid,
            oracle_kind=oracle,
            outcome="failed" if bad else "passed",
            actual="private-actual",
            source="private-source",
            expected=expected if aid == "seed" else {"target": "message"},
            diff="private-diff",
        )
        if ui:
            data["step"] = "visible"
            data["actual"] = (
                {"error": "private-actual"} if bad else {"target": "message", "matched": True}
            )
        if aid == "seed" and mutation == "identity":
            data["proof_id"] = "another"
        w.emit("assertion", test, **data)
        if aid == "seed" and mutation == "duplicate":
            w.emit("assertion", test, **data)
        if ui:
            w.emit(
                "step.end",
                test,
                step="visible",
                status="fail" if bad else "ok",
                **({} if mutation == "unknown children" else {"children": 0}),
                operation={**op, "dispatch": "raised" if bad else "returned"},
            )
    if mutation == "late":
        w.emit("step.start", test, step="private-revoke", target="private-button")
        w.emit("step.end", test, step="private-revoke", status="fail", error="private-timeout")
    w.emit("test.end", test, status="failed" if failed else "passed", rerun=mutation == "rerun")
    return bool(failed)


def test_same_red_variants_are_compared_independently(tmp_path, capsys):
    early = dict(failed=("seed",), omit=("screen", "record", "keyboard"))
    before = replay(tmp_path, "before", [("x", {}), ("y", early), ("z", {})], workers=True)
    after = replay(tmp_path, "after", [("z", {}), ("y", {}), ("x", early)])
    args = ["inspect", str(after), "--compare", str(before)]
    assert main(args + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["diagnostic_only"] is True
    assert data["baseline"] == dict(run_id="before", variants=3, failed=3, required=12, observed=9)
    assert data["current"] == {**data["baseline"], "run_id": "after"}
    assert data["counts"] == dict(
        lost_required=3, restored_required=3, first_failure_changed=2, outcome_changed=2
    )
    x, y = data["changes"]
    assert (x["variant_id"], y["variant_id"]) == ("x", "y")
    for row, reason, side in ((x, "lost_required", "before"), (y, "restored_required", "after")):
        assert row["before"] == row["after"] == "failed"
        assert {
            item["assertion_id"]: item[side]["oracle"]
            for item in row["assertions"]
            if reason in item["reasons"]
        } == {"screen": "ui", "record": "api", "keyboard": "custom"}
        assert row["first_failure"][side]["assertion_id"] == "keyboard"
    assert x["first_failure"]["before"]["event_id"].startswith("gw0:")
    assert x["first_failure"]["after"]["assertion_id"] == "seed"
    assert compare_runs(before, before)["changes"] == []
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "keyboard (custom, gw0:" in text and "seed (custom, controller:" in text
    assert "lost_required=3" in text and "save / screen" in text
    assert "private" not in text + json.dumps(data)


@pytest.mark.parametrize("workers", [False, True])
def test_failed_step_precedes_cleanup_assertion(tmp_path, capsys, workers):
    a = replay(tmp_path, "a", [("x", {})])
    opts = dict(omit=("screen", "record"), mutation="earlier")
    b = replay(tmp_path, "b", [("x", opts)], workers=workers)
    worker = "gw0" if workers else "controller"
    steps = dict(first=f"{worker}:5", last=f"{worker}:6")
    delta = compare_runs(a, b)
    assert delta["counts"] == {"lost_required": 2}
    (row,) = delta["changes"]
    assert "first_failure" not in row
    assert row["failed_steps"] == dict(before=None, after=steps)
    assert compare_runs(b, a)["changes"][0]["failed_steps"] == dict(before=steps, after=None)
    assert main(["inspect", str(b), "--compare", str(a)]) == 0
    text = capsys.readouterr().out
    assert f"after failed steps (first {worker}:5, last {worker}:6)" in text
    assert "private" not in text + json.dumps(delta)
    assert not compare_runs(b, b)["changes"]


def test_steps_after_failed_assertions_and_foreign_proofs(tmp_path):
    a = replay(tmp_path, "a", [("x", {})])
    b = replay(tmp_path, "b", [("x", dict(failed=("screen",)))])
    (change,) = compare_runs(a, b)["changes"]
    assert change["first_failure"]["after"]["event_id"] == "controller:5"
    assert change["failed_steps"] == dict(
        before=None, after=dict(first="controller:6", last="controller:6")
    )
    c = replay(tmp_path, "c", [("x", dict(mutation="earlier foreign", omit=("record",)))])
    with pytest.raises(ComparisonError, match="requires verified passes or violated failures"):
        compare_runs(a, c)
    d = replay(tmp_path, "d", [("x", dict(mutation="earlier"))])
    assert compare_runs(a, d)["changes"] == []


def test_optional_loss_and_status_are_independent(tmp_path):
    a = replay(tmp_path, "a", [("x", dict(optional=("record",)))])
    b = replay(tmp_path, "b", [("x", dict(optional=("record",), omit=("record",), failed=()))])
    delta = compare_runs(a, b)
    assert delta["counts"] == dict(
        observation_removed=1, status_changed=1, outcome_changed=1, first_failure_changed=1
    )
    assert delta["changes"][0]["first_failure"]["after"] is None
    assert delta["baseline"]["observed"] == delta["current"]["observed"] == 3


def test_order_alone_can_move_the_first_failure(tmp_path):
    opts = dict(failed=("record", "screen"))
    a = replay(tmp_path, "a", [("x", opts)])
    b = replay(tmp_path, "b", [("x", dict(**opts, order=list(reversed(CHECKS))))])
    delta = compare_runs(a, b)
    assert delta["counts"] == {"first_failure_changed": 1}
    first = delta["changes"][0]["first_failure"]
    assert (first["before"]["assertion_id"], first["after"]["assertion_id"]) == ("screen", "record")


def test_expectations_are_typed_and_private(tmp_path, capsys):
    a, b, c = [
        replay(tmp_path, name, [("x", dict(expected=value, failed=()))])
        for name, value in (
            ("a", {"x": True, "y": "private-expected"}),
            ("b", {"y": "private-expected", "x": True}),
            ("c", {"x": 1, "y": "private-expected"}),
        )
    ]
    assert compare_runs(a, b)["changes"] == []
    assert compare_runs(a, c)["counts"] == {"expected_changed": 1}
    for flags in ([], ["--json"]):
        assert main(["inspect", str(c), "--compare", str(a), *flags]) == 0
        text = capsys.readouterr().out
        assert "expected_changed" in text and "private" not in text


def test_plan_drift_is_separate_from_observation_loss(tmp_path):
    a = replay(tmp_path, "a", [("old", {}), ("x", {})])
    b = replay(
        tmp_path,
        "b",
        [
            (
                "x",
                dict(
                    checks=dict(seed="custom", screen="api", keyboard="custom", new="api"),
                    optional=("seed",),
                    digest="sha256:" + "b" * 64,
                ),
            ),
            ("added", {}),
        ],
    )
    delta = compare_runs(a, b)
    assert delta["counts"] == dict(
        plan_digest_changed=1,
        variant_removed=1,
        variant_added=1,
        required_changed=1,
        oracle_changed=1,
        declaration_removed=1,
        declaration_added=1,
    )
    screen = next(c for c in delta["changes"][-1]["assertions"] if c["assertion_id"] == "screen")
    assert (screen["before"]["oracle"], screen["after"]["oracle"]) == ("ui", "api")


@pytest.mark.parametrize(
    "options",
    [
        dict(mutation="fake ui"),
        dict(mutation="unknown flags"),
        dict(mutation="unknown children"),
        dict(mutation="identity"),
        dict(mutation="duplicate"),
        dict(mutation="duplicate declaration"),
        dict(mutation="rerun"),
        dict(omit=("record",), failed=()),
        dict(optional=tuple(CHECKS)),
        dict(checks={"keyboard\n": "api"}, failed=("keyboard\n",)),
    ],
)
def test_reject_ambiguous_proof(tmp_path, options):
    a = replay(tmp_path, "a", [("x", {})])
    b = replay(tmp_path, "b", [("x", options)])
    with pytest.raises(ComparisonError, match="current"):
        compare_runs(a, b)


def test_incompatible_inputs_never_report_a_clean_comparison(tmp_path, capsys):
    variants: list[tuple[str, dict[str, str]]] = [("x", {})]
    a = replay(tmp_path, "a", variants)
    other = replay(tmp_path, "other", variants, project="other")
    control = replay(tmp_path, "control", variants, control={"name": "private-control"})
    duplicate = replay(tmp_path, "duplicate", variants + [("x", dict(number="2"))])
    broken = replay(tmp_path, "damaged", variants)
    with (broken / "run.jsonl").open("ab") as stream:
        stream.write(b'{"private')
    for bad in (other, control, duplicate, broken, tmp_path / "missing"):
        assert main(["inspect", str(a), "--compare", str(bad), "--json"]) == 2
        out, err = capsys.readouterr()
        assert not out and "comparison failed" in err and "private" not in err
