"""An outlier can fall outside both profiles' top N. Match before trimming."""

import json
from typing import Any

import pytest

from testence import timing
from testence.assurance import POLICY_DIGEST
from testence.cli import main
from testence.evidence import EvidenceWriter
from testence.identity import proof_id
from testence.profiling import Profiler
from testence.timing_changes import ComparedSteps, changes, render_changes


def pair(
    worker="gw1", seq=9, step="s37", method="expect_text", **extra
) -> tuple[dict[str, Any], dict[str, Any]]:
    fields = dict(
        project_id="local",
        case_id="example",
        variant_id="a",
        step=step,
        worker=worker,
        test="synthetic-private",
        proof_id="proof",
        attempt_id="one",
        depth=0,
        plan_digest="plan",
        test_digest="code",
        policy_digest="policy",
    )
    fields.update(extra)
    start = {
        **fields,
        "intent": "synthetic-private",
        "target": "synthetic-private",
        "source_line": 23,
        "operation": {"method": method, "dispatch": "not_called"},
    }
    end = {
        **fields,
        "seq": seq,
        "status": "ok",
        "children": 0,
        "operation": {"method": method, "dispatch": "returned"},
    }
    return start, end


def result(a, b, limit=5, issue=None, invalid=0):
    doc: dict[str, Any] = {"profiles": {}, "workload": {}}
    for side in ("before", "after"):
        doc["profiles"][side] = {"unpaired_or_invalid": invalid}
        doc["workload"][side] = {"issues": [issue] if issue else []}
    return changes(a, b, doc, limit)


def test_largest_change_can_be_below_both_profiles_and_move_to_a_different_worker():
    a, b = ComparedSteps(), ComparedSteps()
    for index, worker, small, seq in ((a, "gw1", 12.6, 4), (b, "gw0", 8.5, 43)):
        profiler = Profiler(1, repeated=index)
        for i, (step, ms) in enumerate((("s1", 600), ("s2", small))):
            start, end = pair(worker, seq + i * 2, step)
            profiler.feed(dict(start, kind="step.start"))
            profiler.feed(dict(end, kind="step.end", duration_ms=ms))
        assert profiler.steps[0]["step"] == "s1"
    report = result(a, b, limit=1)
    assert report["matched"] == report["before_ok"] == report["after_ok"] == 2
    (row,) = report["rows"]
    assert row["delta_ms"] == -4.1 and row["method"] == "expect_text"
    assert row["source_line"] == 23
    text = " ".join(render_changes(report, 1))
    assert "gw1 seq=6 -> gw0 seq=45" in text
    assert "synthetic-private" not in text + json.dumps(report)


def test_ranking_uses_absolute_deltas_and_keeps_all_counts():
    a, b = ComparedSteps(), ComparedSteps()
    for i, ms in enumerate((30.3, 1.2, 0.0, 10.0)):
        args = pair(seq=2 * i + 1, step=str(i), method="synthetic-private")
        a.add(*args, 10)
        b.add(*args, ms)
    report = result(a, b, limit=2)
    assert report["matched"] == 4
    assert [r["delta_ms"] for r in report["rows"]] == [20.3, -10.0]
    assert "synthetic-private" not in json.dumps(report)


@pytest.mark.parametrize(
    "field",
    [
        "case_id",
        "variant_id",
        "step",
        "project_id",
        "test",
        "test_digest",
        "plan_digest",
        "policy_digest",
        "source_line",
        "method",
        "intent",
        "target",
        "depth",
        "children",
    ],
)
def test_changed_positions_do_not_match(field):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 15)
    start, end = pair()
    if field in ("target", "intent", "source_line"):
        start[field] = 28 if field == "source_line" else "other"
    elif field == "method":
        start, end = pair(method="click")
    elif field == "children":
        end[field] = 1
    else:
        start[field] = end[field] = 1 if field == "depth" else "other"
    b.add(start, end, 10)
    assert result(a, b)["matched"] == 0


@pytest.mark.parametrize(
    "fault",
    ["seq", "worker", "dispatch", "proof", "source", "missing", "long", "status", "nested", "bool"],
)
def test_no_unsafe_or_incomplete_rows(fault):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 10)
    start, end = pair()
    if fault == "seq":
        end["seq"] = True
    elif fault == "worker":
        start["worker"] = end["worker"] = "synthetic-private"
    elif fault == "dispatch":
        end["operation"]["dispatch"] = "not_called"
    elif fault == "proof":
        end["proof_id"] = "other"
    elif fault == "source":
        start["source_line"] = True
    elif fault == "missing":
        start.pop("test_digest")
    elif fault == "long":
        start["intent"] = "x" * 1025
    elif fault == "status":
        end["status"] = "fail"
    elif fault == "nested":
        end["depth"] = 1
    else:
        end["children"] = False
    b.add(start, end, 20)
    assert result(a, b)["matched"] == 0


@pytest.mark.parametrize("status", ["ok", "fail"])
def test_duplicate_never_uses_the_first_or_last_sample(status):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 10)
    b.add(*pair(), 20)
    start, end = pair(seq=18)
    end["status"] = status
    b.add(start, end, 30)
    assert result(a, b)["matched"] == 0


@pytest.mark.parametrize(
    "issue",
    [
        "incomplete_run",
        "repeated_attempt",
        "duplicate_test_or_variant",
        "invalid_operations",
        "unpaired_attempts",
        "unexpected",
    ],
)
def test_withhold_ambiguous_ledgers_even_when_a_position_matches(issue):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 1)
    b.add(*pair(), 2)
    assert result(a, b, issue=issue)["withheld"] == "incomplete_or_ambiguous"
    assert result(a, b, invalid=1)["rows"] == []
    assert result(a, b, issue="nonpassing_test")["matched"] == 1


def test_missing_identity_cannot_hide_a_duplicate():
    a, b = ComparedSteps(), ComparedSteps()
    start, end = pair()
    start.pop("project_id")
    a.add(start, end, 3)
    a.add(*pair(), 8)
    b.add(*pair(), 4)
    assert result(a, b)["withheld"] == "invalid_position"


def test_unclosed_second_observation_and_unavailable_profile_block_matching():
    a, b = ComparedSteps(), ComparedSteps()
    profiler = Profiler(1, repeated=a)
    a.add(*pair(), 10)
    b.add(*pair(), 20)
    start, _ = pair()
    profiler.feed(dict(start, kind="step.start"))
    assert result(a, b, invalid=profiler.result()["unpaired_or_invalid"])["rows"] == []
    assert changes(a, b, {"profiles": {"before": None}}, 1)["rows"] == []


@pytest.mark.parametrize("field", ["producer", "engine_type", "weakenings"])
def test_changed_producer_or_weakened_action_is_excluded(field):
    a, b = ComparedSteps(), ComparedSteps()
    a.add(*pair(), 10)
    start, end = pair()
    if field == "weakenings":
        start[field] = ["fast-actionability"]
    else:
        start["operation"][field] = end["operation"][field] = "different"
    b.add(start, end, 40)
    assert result(a, b)["matched"] == 0


def test_cap_withholds_entire_section():
    a, b = ComparedSteps(max_positions=1), ComparedSteps()
    a.add(*pair(), 1)
    b.add(*pair(), 2)
    a.add(*pair(step="s38"), 5)
    assert result(a, b)["withheld"] == "capacity"
    assert result(a, b)["rows"] == []


def save(root, name, child, *, sibling=None):
    test = "test_example.py::test_state"
    plan = "sha256:" + "a" * 64
    with EvidenceWriter(root, run_id=name, project_id="local", worker="") as writer:
        writer.emit("run.start")
        writer.emit("collection.end", selected=1, nodeids=[test], errors=0)
        writer.bind_test(
            test,
            identity=dict(
                project_id="local",
                case_id="state",
                variant_id="default",
                attempt_id="one",
                proof_id=proof_id(name, "state", "default", "one"),
            ),
            plan={"digest": plan},
            plan_digest=plan,
            test_digest=plan,
            policy_digest=POLICY_DIGEST,
            claims=["state"],
            assertions=[dict(id="a", claim_id="state", oracle="api", required=True)],
        )
        writer.emit("test.start", test=test)
        for depth in (0, 1):
            writer.emit(
                "step.start",
                test=test,
                step=f"s{depth}",
                intent="private-label",
                source_line=10 + depth,
                depth=depth,
            )
        writer.emit(
            "step.end", test=test, step="s1", depth=1, children=0, status="ok", duration_ms=child
        )
        if sibling is not None:
            writer.emit(
                "step.start", test=test, step="s2", depth=1, intent="private-label", source_line=12
            )
            writer.emit(
                "step.end",
                test=test,
                step="s2",
                depth=1,
                children=0,
                status="ok",
                duration_ms=sibling,
            )
        writer.emit(
            "step.end",
            test=test,
            step="s0",
            depth=0,
            children=1 if sibling is None else 2,
            status="ok",
            duration_ms=child + (sibling or 0) + 200,
        )
        writer.emit(
            "assertion",
            test=test,
            assertion_id="a",
            claim_id="state",
            oracle_kind="api",
            source="synthetic",
            expected={"ok": True},
            actual={"ok": True},
            outcome="passed",
        )
        writer.emit(
            "test.end", test=test, status="passed", duration_ms=child + (sibling or 0) + 220
        )
        writer.emit(
            "run.end", run_status="passed", exit_code=0, duration_ms=child + (sibling or 0) + 250
        )
    return writer.run_dir


def test_cli_subtracts_the_child_once_and_preserves_every_previous_comparison_field(
    tmp_path, capsys
):
    a, b = save(tmp_path, "first", 90), save(tmp_path, "second", 20)
    assert main(["timing", str(a), str(b), "--top", "1", "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    section = doc.pop("step_changes")
    assert section["matched"] == 2
    (row,) = section["rows"]
    assert (row["before_ms"], row["after_ms"], row["delta_ms"]) == (90, 20, -70)
    old = timing.compare(*(timing.load(f, profile_limit=1, include_workload=True) for f in (a, b)))
    assert doc == json.loads(json.dumps(old))
    assert "Matched ok steps" not in timing.render(old)
    assert "step_changes" not in timing.load(a)
    assert "private-label" not in json.dumps(section)
