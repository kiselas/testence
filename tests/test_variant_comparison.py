"""Execution deltas must survive masked names, shared case IDs and xdist."""

import json
from typing import Any

import pytest

from testence.cli import main
from testence.evidence.writer import EvidenceWriter
from testence.identity import proof_id
from testence.variant_comparison import ComparisonError, compare_variants, render_variants

A = ("private-a", "one", "passed")
B = ("private-b", "two", "passed")
MASK = "private[<redacted>]"


def run(
    root,
    name,
    rows=(A, B),
    *,
    project="shop",
    mode=None,
    reverse=False,
    fault="",
    collection_fields=None,
    end_fields=None,
):
    failed = any(status in ("failed", "broken") for _, _, status in rows)
    opts = {"xdist_dist": mode} if mode else {}
    end: dict[str, Any] = dict(
        exit_code=int(failed),
        run_status="failed" if failed else "passed",
        collection_errors=0,
        deselected=0,
        reruns=0,
    )
    if end_fields:
        end.update(end_fields)

    def execute(w, worker, index):
        inventory = [
            dict(project_id=project, case_id="private-case", variant_id=v, nodeid=n)
            for n, v, _ in rows
        ]
        if fault == "worker selection" and index == 1:
            inventory[0]["variant_id"] = "elsewhere"
        selection = dict(
            selected=len(rows),
            nodeids=[r[0] for r in rows],
            cases=inventory,
            errors=0,
            deselected=0,
            **opts,
        )
        if mode:
            selection["xdist_workers"] = 3 if fault == "worker count" else 2
        if fault == "nodeids":
            selection["nodeids"][0] = "private-wrong"
        if fault == "deselection":
            selection["deselected"] = 1
        if collection_fields:
            selection.update(collection_fields)
        if fault.startswith(("collection.", "testplan.")):
            w.emit(fault)
        if fault != "no collection":
            w.emit("collection.end", **selection)
        if fault == "duplicate collection":
            w.emit("collection.end", **selection)
        for i, (node, variant, status) in enumerate(rows):
            if mode == "load" and (i + int(reverse)) % 2 != index:
                continue
            if fault == "missing" and i == 0 and index == 0:
                continue
            attempt = f"attempt-{worker}-{i + 1}"
            identity = dict(
                case_id="private-case",
                variant_id=variant,
                nodeid=node,
                attempt_id=attempt,
                proof_id=proof_id(name, "private-case", variant, attempt),
            )
            if fault == "proof":
                identity["proof_id"] = "private-fake"
            w.bind_test(node, identity=identity)
            if fault != "no start":
                w.emit("test.start", node)
            fields: dict[str, Any] = {}
            if fault in {"rerun", "synthetic"}:
                fields[fault] = True
            if fault == "substitution" and i == 0:
                fields["variant_id"] = rows[1][1]
            if fault == "missing node":
                fields["nodeid"] = None
            if fault == "attempt":
                fields["attempt_id"] = "attempt-controller-100"
            if fault != "no end":
                w.emit("test.end", node, status=status, **fields)
            w.unbind_test(node)

    with EvidenceWriter(root, name, worker="", project_id=project) as w:
        w.emit("run.start", control="synthetic" if fault == "control" else None, **opts)
        if mode:
            for i in range(2):
                worker = f"gw{i}"
                if fault == "unsafe worker" and i == 1:
                    worker = "private-worker"
                with EvidenceWriter(root, name, worker=worker, project_id=project) as shard:
                    shard.emit("run.start", **opts)
                    execute(shard, worker, i)
                    if fault != "no worker end":
                        shard.emit("run.end", **end)
        else:
            execute(w, "controller", 0)
        w.emit("run.end", **end)
    return w.run_dir


def test_rebinding_despite_more_passes_and_no_visible_name_change(tmp_path, capsys):
    old = run(tmp_path, "old")
    new = run(
        tmp_path, "new", [B, ("private-a", "new", "passed"), ("private-c", "three", "passed")]
    )
    args = ["inspect", str(new), "--compare-variants", str(old)]
    assert main(args + ["--json"]) == 1
    output = capsys.readouterr().out
    assert "private" not in output
    result = json.loads(output)
    assert result == dict(
        diagnostic_only=True,
        preserved=False,
        baseline=2,
        current=3,
        current_outcomes={"passed": 3},
        retained=1,
        removed=1,
        added=2,
        variant_id_changed=1,
        status_changed=0,
        changes=[
            dict(
                kind="variant_id_changed",
                baseline=dict(event_id="controller:4", status="passed"),
                current=dict(event_id="controller:6", status="passed"),
            ),
            dict(kind="added", current=dict(event_id="controller:8", status="passed")),
        ],
    )
    assert main(args) == 1
    text = capsys.readouterr().out
    assert "private" not in text and "controller:4 passed -> current controller:6 passed" in text
    assert main(["inspect", str(new), "--compare", str(old)]) == 2
    with pytest.raises(SystemExit) as exc:
        main(args + ["--compare", str(old)])
    assert exc.value.code == 2


@pytest.mark.parametrize("status", ["passed", "skipped", "failed", "broken"])
def test_addition_direction_and_existing_outcomes(tmp_path, status):
    old = run(tmp_path, "old", [A])
    new = run(tmp_path, "new", [("private-b", "two", status), A])
    assert compare_variants(old, new)["preserved"] is (status == "passed")
    assert not compare_variants(new, old)["preserved"]
    same = compare_variants(new, new)
    assert same["preserved"] and not same["changes"]
    assert f"{status}=" in render_variants(same)


def test_swapped_skips_same_totals_and_identity(tmp_path):
    old = run(tmp_path, "old", [(MASK, "a", "passed"), (MASK, "b", "skipped")])
    new = run(tmp_path, "new", [(MASK, "a", "skipped"), (MASK, "b", "passed")])
    report = compare_variants(old, new)
    assert not report["preserved"] and report["status_changed"] == 2
    assert [row["current"]["status"] for row in report["changes"]] == ["skipped", "passed"]


@pytest.mark.parametrize("node,other", [(MASK, B), ("same", ("same", "other", "passed"))])
def test_ambiguous_names_never_pair(tmp_path, node, other):
    old = run(tmp_path, "old", [(node, "a", "passed"), other])
    new = run(tmp_path, "new", [(node, "b", "passed"), other])
    delta = compare_variants(old, new)
    assert not delta["preserved"] and delta["variant_id_changed"] == 0
    assert [r["kind"] for r in delta["changes"]] == ["removed", "added"]


def test_identical_clipped_labels_and_shared_variant(tmp_path):
    prefix = "x" * 510
    rows = [(prefix + tail, "same", "passed") for tail in "ab"]
    old = run(tmp_path, "old", rows)
    new = run(tmp_path, "new", rows[::-1])
    assert compare_variants(old, new)["retained"] == 2
    assert not compare_variants(old, run(tmp_path, "other", rows[:1]))["preserved"]


def test_worker_redistribution_and_each_scope(tmp_path):
    old = run(tmp_path, "old", mode="load")
    new = run(tmp_path, "new", mode="load", reverse=True)
    each = run(tmp_path, "each", mode="each")
    assert compare_variants(old, new)["preserved"]
    assert compare_variants(run(tmp_path, "serial"), new)["preserved"]
    assert compare_variants(each, each)["retained"] == 4
    with pytest.raises(ComparisonError):
        compare_variants(each, new)


@pytest.mark.parametrize(
    "fault", ["worker count", "worker selection", "missing", "no worker end", "unsafe worker"]
)
@pytest.mark.parametrize("mode", ["load", "each"])
def test_invalid_worker_evidence(tmp_path, mode, fault):
    bad = run(tmp_path, "bad", mode=mode, fault=fault)
    with pytest.raises(ComparisonError, match="current"):
        compare_variants(run(tmp_path, "good", mode=mode), bad)


@pytest.mark.parametrize(
    "fault",
    [
        "no collection",
        "control",
        "collection.skip",
        "collection.error",
        "collection.deselected",
        "testplan.unresolved",
        "duplicate collection",
        "nodeids",
        "deselection",
        "missing",
        "proof",
        "substitution",
        "attempt",
        "no start",
        "no end",
        "missing node",
        "rerun",
        "synthetic",
    ],
)
def test_bad_input_with_valid_manifest(tmp_path, fault):
    rows = [(MASK, "a", "passed"), (MASK, "b", "passed")]
    bad = run(tmp_path, "bad", rows, fault=fault)
    with pytest.raises(ComparisonError, match="baseline"):
        compare_variants(bad, run(tmp_path, "ok", rows))


@pytest.mark.parametrize(
    "overrides",
    [
        {"collection_fields": {"errors": False}},
        {"collection_fields": {"deselected": 0.0}},
        {"end_fields": {"collection_errors": False}},
        {"end_fields": {"deselected": 0.0}},
        {"end_fields": {"reruns": False}},
    ],
)
def test_zero_like_counts_do_not_prove_complete_variants(tmp_path, overrides):
    good = run(tmp_path, "ok", mode="load")
    bad = run(tmp_path, "bad", mode="load", **overrides)
    with pytest.raises(ComparisonError, match="current"):
        compare_variants(good, bad)
    with pytest.raises(ComparisonError, match="baseline"):
        compare_variants(bad, good)


def test_duplicate_hidden_identifier_and_wrong_project(tmp_path):
    good = run(tmp_path, "old")
    for bad in (
        run(tmp_path, "duplicate", [A, A]),
        run(tmp_path, "foreign", project="foreign"),
        run(tmp_path, "hidden", [("node", "<redacted>", "passed")]),
    ):
        with pytest.raises(ComparisonError):
            compare_variants(good, bad)


def test_torn_and_corrupt_evidence_suppresses_payload(tmp_path, capsys):
    old = run(tmp_path, "old")
    bad = run(tmp_path, "private-bad")
    with (bad / "run.jsonl").open("ab") as stream:
        for tail in (b"private", b"\n"):
            stream.write(tail)
            stream.flush()
            assert main(["inspect", str(bad), "--compare-variants", str(old)]) == 2
            captured = capsys.readouterr()
            assert not captured.out and "current" in captured.err and "private" not in captured.err
