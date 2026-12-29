"""A faster wall clock with missing work must not earn a speed percentage."""

import json
from typing import Any

import pytest

from testence import timing
from testence.assurance import POLICY_DIGEST
from testence.cli import main
from testence.evidence import EvidenceWriter
from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_workload import comparison, describe

PLAN = "sha256:" + "0" * 64
CODE = "sha256:" + "a" * 64


def write_run(root, name, ms=1000, *, count=2, fault="", polls=None, waits=None):
    with EvidenceWriter(root, run_id=name, project_id="local", worker="") as writer:
        tests = [f"test_save[{i}]" for i in range(count)]
        writer.emit("run.start")
        writer.emit("collection.end", selected=count, nodeids=tests, errors=0)
        writer.emit("note", lifecycle_phase="page.create", duration_ms=700)
        for i, test in enumerate(tests):
            if fault == "omitted" and i == 1:
                continue
            variant = str(i) if fault != "variant" else str(1 - i)
            identity = dict(
                project_id="local",
                case_id="save",
                variant_id=variant,
                attempt_id="one",
                nodeid=test,
            )
            check = "a.replaced" if fault == "check" else "a.state"
            writer.bind_test(
                test,
                identity=identity,
                plan={"digest": PLAN},
                plan_digest=PLAN,
                test_digest="sha256:" + "b" * 64 if fault == "code" else CODE,
                policy_digest=POLICY_DIGEST,
                claims=["state"],
                assertions=[dict(id=check, claim_id="state", oracle="api", required=True)],
            )
            writer.emit("test.start", test=test)
            writer.emit("note", test=test, lifecycle_phase="page.create", duration_ms=20 + i * 10)
            writer.emit("test.phase", test=test, phase="call", duration_ms=ms / 4)
            moves = ["fill", "click"]
            if fault == "order":
                moves.reverse()
            elif fault == "shortcut":
                moves.pop()
                writer.emit("api.request", test=test, method="POST", duration_ms=3)
            for step, method in enumerate(moves):
                writer.emit("step.start", test=test, step=str(step))
                writer.emit(
                    "step.end",
                    test=test,
                    step=str(step),
                    status="ok",
                    duration_ms=2,
                    operation={"method": method, "dispatch": "returned"},
                )
            if waits:
                writer.emit(
                    "test.waits",
                    test=test,
                    by_op={op: {"ms": ms / 4, "n": n} for op, n in waits[i].items()},
                )
            if polls:
                calls, attempts = polls[i]
                writer.emit("api.request", test=test, method="GET", duration_ms=2)
                writer.emit("api.request", test=test, method="GET", duration_ms=3, attempts=calls)
                writer.emit(
                    "oracle", test=test, observation={"attempts": attempts, "elapsed_ms": ms / 4}
                )
            if fault != "missing" or i == 0:
                writer.emit(
                    "assertion",
                    test=test,
                    assertion_id=check,
                    claim_id="state",
                    oracle_kind="api" if fault != "relabeled" else "ui",
                    source="synthetic",
                    expected={"ok": True},
                    actual={"ok": True},
                    outcome="passed",
                )
            writer.emit(
                "test.end",
                test=test,
                status="skipped" if fault == "skip" else "passed",
                duration_ms=ms / 3,
                rerun=fault == "retry",
            )
        if fault != "truncated":
            writer.emit("run.end", run_status="passed", exit_code=0, duration_ms=ms)
    return writer.run_dir


def test_reports_change_for_matching_observations(tmp_path, capsys):
    one = write_run(tmp_path, "first")
    two = write_run(tmp_path, "second", 800)
    assert main(["timing", str(one), str(two), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)["workload"]
    assert data["wall_change_pct"] == -20 and not data["differences"]
    for row in [data["before"], data["after"]]:
        assert row["attempts"] == row["confirmed"] == row["verified"] == 2
        assert row["page_p50_ms"] == 25 and row["page_total_ms"] == 50 and row["page_p95_ms"] == 30
        assert row["test_pages"] == 2 and row["workers"] == 1
    assert main(["timing", str(one), str(two)]) == 0
    text = capsys.readouterr().out
    assert "-20.00%" in text and "2/2 required checks" in text


@pytest.mark.parametrize(
    "changed",
    [
        [(2, 1), (6, 3)],
        [(6, 1), (2, 3)],
        [(2, 3), (6, 1)],
        [(2, 1), (2, 1)],
        [(2, 1), (None, 3)],
        [(2, 1), (6, True)],
    ],
)
def test_comparison_accounts_for_folded_reads_per_variant(tmp_path, changed):
    baseline = [(2, 1), (6, 3)]
    first = timing.load(write_run(tmp_path, "a", polls=baseline), include_workload=True)
    second = timing.load(write_run(tmp_path, "b", ms=500, polls=changed), include_workload=True)
    assert first["api"] == second["api"] == {"calls": 4, "ms": 10}
    assert first["polling"]["api_calls"] == 8 and first["polling"]["elapsed_ms"] == 500
    assert sorted(t["polling"]["api_calls"] for t in first["by_test"]) == [2, 6]
    assert "8 calls, 4 events" in timing.render(first)
    doc = timing.compare(first, second)
    report = doc["workload"]
    assert report["wall_change_pct"] == (-50 if changed == baseline else None)
    if changed != baseline:
        assert report["differences"] == ["polling"] and "withheld" in timing.render(doc)
    if changed[-1][0] is None or changed[-1][1] is True:
        assert "invalid_polling" in report["after"]["issues"]
        assert timing.compare(second, second)["workload"]["wall_change_pct"] is None


@pytest.mark.parametrize(
    ("fault", "issue"),
    [
        ("smaller", "variants"),
        ("code", "revisions"),
        ("variant", "variants"),
        ("check", "observations"),
        ("order", "operations"),
        ("shortcut", "operations"),
        ("missing", "assurance_gap"),
        ("relabeled", "assurance_gap"),
        ("skip", "nonpassing_test"),
        ("omitted", "collection_mismatch"),
        ("retry", "repeated_attempt"),
        ("truncated", "incomplete_shards"),
    ],
)
def test_incomparable_run_retains_diagnostic_deltas(tmp_path, fault, issue):
    a = timing.load(write_run(tmp_path, "first"), include_workload=True)
    b = timing.load(
        write_run(tmp_path, "second", 200, count=1 if fault == "smaller" else 2, fault=fault),
        include_workload=True,
    )
    doc = timing.compare(a, b)
    report = doc["workload"]
    assert report["wall_change_pct"] is None
    assert issue in report["differences"] + report["after"]["issues"]
    assert "withheld" in timing.render(doc) and "-80.00%" not in timing.render(doc)
    assert any(r["delta_ms"] is not None for r in doc["by_test"])


@pytest.mark.parametrize(
    ("changed", "different"),
    [
        ([{"expect_count": 1, "click": 1}, {"expect_url": 1}], False),
        ([{"expect_url": 1, "click": 1}, {"expect_count": 1}], True),
        ([{"click": 1}, {"expect_url": 1}], True),
        ([{"click(fast)": 1, "expect_count": 1}, {"expect_url": 1}], True),
        ([{"click": 1, "expect_count": 2}, {"expect_url": 1}], True),
    ],
)
def test_engine_waits_detect_changed_checks_per_variant(tmp_path, changed, different):
    baseline = [{"click": 1, "expect_count": 1}, {"expect_url": 1}]
    first = timing.load(write_run(tmp_path, "one", waits=baseline), include_workload=True)
    second = timing.load(write_run(tmp_path, "two", ms=400, waits=changed), include_workload=True)
    report = timing.compare(first, second)["workload"]
    assert report["differences"] == (["operations"] if different else [])
    assert report["wall_change_pct"] == (None if different else -60)


def test_unbound_targets_follow_the_step_and_variant_without_exposing_values(tmp_path):
    rows = read_raw_run(write_run(tmp_path, "same", waits=[{"expect_count": 2}] * 2))
    for event in rows:
        if event["kind"] == "step.end":
            event.pop("operation", None)
        if event["kind"] == "step.start":
            event["target"] = f"synthetic-{event['variant_id']}-{event['step']}"

    def summary(events):
        return {"workload": describe(events, reconcile_events(events)), "wall_ms": 1000}

    original = summary(rows)
    starts = [e for e in rows if e["kind"] == "step.start"]
    assert len(starts) == 4
    assert comparison(original, summary(rows))["wall_change_pct"] == 0
    for other in starts[1:]:
        one = starts[0]
        one["target"], other["target"] = other["target"], one["target"]
        report = comparison(original, summary(rows))
        assert report["differences"] == ["operations"]
        assert report["wall_change_pct"] is None
        assert "synthetic-" not in json.dumps(report)
        one["target"], other["target"] = other["target"], one["target"]


@pytest.mark.parametrize("damage", ["missing_start", "missing_end", "duplicate", "bad_target"])
def test_damaged_step_pairs_cannot_earn_a_speedup_even_against_themselves(tmp_path, damage):
    raw = read_raw_run(write_run(tmp_path, "damaged"))
    kind = "step.end" if damage == "missing_end" else "step.start"
    i = next(i for i, event in enumerate(raw) if event["kind"] == kind)
    if damage == "duplicate":
        raw.insert(i, raw[i].copy())
    elif damage == "bad_target":
        raw[i]["target"] = ["malformed"]
    else:
        raw.pop(i)
    one: dict[str, Any] = {"workload": describe(raw, reconcile_events(raw)), "wall_ms": 1000}
    assert "invalid_operations" in one["workload"]["issues"]
    assert comparison(one, one)["wall_change_pct"] is None


@pytest.mark.parametrize("count", [None, 0, -1, True, 2.5, "1"])
def test_malformed_engine_counts_cannot_confirm_a_speedup(tmp_path, count):
    run = write_run(tmp_path, "invalid", waits=[{"expect_url": count}, {"click": 1}])
    first = timing.load(run, include_workload=True)
    report = timing.compare(first, first)["workload"]
    assert "invalid_operations" in report["before"]["issues"]
    assert report["wall_change_pct"] is None


def test_single_run_does_not_build_a_comparison(tmp_path, monkeypatch, capsys):
    def unexpected(*args):
        raise AssertionError("single run should not compute comparison fingerprints")

    monkeypatch.setattr("testence.timing_workload.describe", unexpected)
    one = write_run(tmp_path, "first")
    assert main(["timing", str(one), "--json"]) == 0
    assert "workload" not in json.loads(capsys.readouterr().out)


def test_missing_worker_end_cannot_hide_behind_controller_and_worker_count_matters(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "serial"))

    def summary(events):
        return {"workload": describe(events, reconcile_events(events)), "wall_ms": 1000}

    def parallel(order):
        rows: list[dict[str, Any]] = [dict(kind="run.start", worker="controller")]
        for i in order:
            for event in raw:
                if event.get("test") and event["test"] != f"test_save[{i}]":
                    continue
                rows.append(dict(event, worker=f"gw{i}"))
        rows.append(
            dict(
                kind="run.end",
                worker="controller",
                duration_ms=1000,
                run_status="passed",
                exit_code=0,
            )
        )
        return rows

    complete = summary(parallel([0, 1]))
    assert comparison(complete, summary(parallel([1, 0])))["wall_change_pct"] == 0
    changed = comparison(summary(raw), complete)
    assert changed["differences"] == ["workers"] and changed["wall_change_pct"] is None
    broken = parallel([1, 0])
    assert broken.pop(-2)["kind"] == "run.end"
    partial = comparison(complete, summary(broken))
    assert partial["wall_change_pct"] is None and "incomplete_shards" in partial["after"]["issues"]


def test_missing_shard_suppresses_poll_counts_in_single_run(tmp_path, monkeypatch):
    events = read_raw_run(write_run(tmp_path, "poll", polls=[(3, 3), (2, 2)]))
    events.insert(1, dict(kind="run.start", worker="gw0"))
    monkeypatch.setattr("testence.metrics.read_raw_run", lambda path: events)
    doc = timing.load(tmp_path)
    assert doc["polling"]["api_events"] == 4
    assert doc["polling"]["api_calls"] is None
    assert all(t["polling"]["elapsed_ms"] is None for t in doc["by_test"])
    assert "? calls" in timing.render(doc)


@pytest.fixture(scope="module")
def operation_rows(tmp_path_factory):
    root = tmp_path_factory.mktemp("operation-pairs")
    raw = read_raw_run(write_run(root, "annotated", polls=[(2, 1), (2, 1)]))
    events = reconcile_events(raw)
    assert not describe(raw, events)["issues"]
    return raw, events


def damaged_work(raw, events):
    workload = describe(raw, events)
    assert "invalid_operations" in workload["issues"]
    report = comparison(
        {"workload": workload, "wall_ms": 1000},
        {"workload": workload, "wall_ms": 100},
    )
    assert report["wall_change_pct"] is None and not report["differences"]
    assert "private" not in json.dumps(report)


def test_missing_api_node_cannot_inherit_the_current_attempt(operation_rows):
    raw, original = operation_rows
    events = [e.copy() for e in original]
    request = next(e for e in events if e["kind"] == "api.request")
    del request["nodeid"]
    damaged_work(raw, events)


@pytest.mark.parametrize("kind", ["step.start", "step.end", "api.request"])
@pytest.mark.parametrize(
    "field",
    ["worker", "project_id", "case_id", "variant_id", "attempt_id", "proof_id", "nodeid", "test"],
)
def test_operations_cannot_borrow_another_attempt_or_worker(operation_rows, kind, field):
    raw, original = operation_rows
    events = [e.copy() for e in original]
    changed = next(e for e in events if e["kind"] == kind)
    changed[field] = "private-other"
    damaged_work(raw, events)


@pytest.mark.parametrize("value", [False, 1, None, [], {}, ""])
def test_step_id_is_not_coerced_to_a_string(operation_rows, value):
    raw, original = operation_rows
    events = [e.copy() for e in original]
    for kind in ("step.start", "step.end"):
        next(e for e in events if e["kind"] == kind)["step"] = value
    damaged_work(raw, events)


@pytest.mark.parametrize("damage", ["crossed", "overlap", "after_end", "before_start", "no_test"])
def test_step_pairs_must_close_in_order_inside_the_attempt(operation_rows, damage):
    raw, original = operation_rows
    events = [e.copy() for e in original]
    i = next(i for i, e in enumerate(events) if e["kind"] == "step.start")
    a, end_a, b, end_b = events[i : i + 4]
    assert [e["kind"] for e in (a, end_a, b, end_b)] == ["step.start", "step.end"] * 2
    events[i : i + 4] = [a, b, end_b, end_a]
    assert not describe(raw, events)["issues"]
    if damage == "crossed":
        events[i : i + 4] = [a, b, end_a, end_b]
    elif damage == "overlap":
        b["step"] = end_b["step"] = a["step"]
    elif damage == "no_test":
        del a["test"], end_a["test"]
    else:
        pair = events[i : i + 4]
        del events[i : i + 4]
        edge = "test.end" if damage == "after_end" else "test.start"
        pos = next(i for i, e in enumerate(events) if e["kind"] == edge) + int(
            damage == "after_end"
        )
        events[pos:pos] = pair
    damaged_work(raw, events)


def test_parallel_workers_can_interleave_steps_with_the_same_id(operation_rows):
    raw, _ = operation_rows
    left, right = [
        [
            dict(e, worker=worker, event_id=f"{worker}:{e['seq']}")
            for e in raw
            if not e.get("test") or e["test"] == f"test_save[{index}]"
        ]
        for index, worker in enumerate(("gw0", "gw1"))
    ]
    assert left and len(left) == len(right)

    def summary(rows):
        complete = [raw[0], *rows, raw[-1]]
        return describe(complete, reconcile_events(complete))

    sequential = summary(left + right)
    mixed = summary([row for pair in zip(left, right, strict=True) for row in pair])
    assert sequential["workers"] == 2 and sequential["verified"] == 2
    assert not sequential["issues"] and sequential == mixed


def test_unattributed_api_call_is_only_allowed_outside_active_attempts(operation_rows):
    raw, original = operation_rows
    events = original.copy()
    request = dict(kind="api.request", method="GET", worker=original[0]["worker"])
    events.insert(1, request)
    assert not describe(raw, events)["issues"]
    events.remove(request)
    i = next(i for i, e in enumerate(events) if e["kind"] == "test.start")
    events.insert(i + 1, request)
    damaged_work(raw, events)


@pytest.mark.parametrize("inside", ["step", "api"])
def test_identical_completion_order_does_not_hide_changed_nesting(operation_rows, inside):
    raw, original = operation_rows
    before = [dict(e, depth=0) for e in original]
    after = before.copy()
    i = next(i for i, e in enumerate(before) if e["kind"] == "step.start")
    a, end_a, b, end_b, request = before[i : i + 5]
    assert request["kind"] == "api.request"
    if inside == "step":
        after[i : i + 4] = [b, a, end_a, end_b]
    else:
        before[i + 2 : i + 5] = [request, b, end_b]
        after[i + 2 : i + 5] = [b, request, end_b]
    left, right = describe(raw, before), describe(raw, after)
    assert not left["issues"] and not right["issues"]
    assert left["operations"] == right["operations"]
    result = comparison({"workload": left, "wall_ms": 1000}, {"workload": right, "wall_ms": 500})
    assert result["differences"] == ["nesting"]
    assert result["wall_change_pct"] is None


def test_old_report_must_rebuild_step_nesting_from_ledger(operation_rows):
    raw, original = operation_rows
    old = describe(raw, original)
    del old["nesting"]
    result = comparison({"workload": old, "wall_ms": 1000}, {"workload": old, "wall_ms": 500})
    assert result["differences"] == ["nesting"] and result["wall_change_pct"] is None
