"""Separate post-step reads from assertions and user actions without retrying either."""

import json
from unittest.mock import Mock

import pytest

from testence import timing
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target
from testence.engine._fingerprint import FingerprintFailure
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore
from testence.profiling import summarize
from testence.timing_fingerprints import FingerprintReads, render_fingerprints

PRIVATE = "synthetic-private-diagnostic"
SAVE = Target("testid", "save")


def pair(step="s1", *, method="click", us=123, ms=1.0, **extra):
    common = dict(test="case", step=step, proof_id="a", variant_id="v")
    start = dict(
        common,
        kind="step.start",
        target=PRIVATE,
        operation=dict(method=method, dispatch="not_called"),
    )
    end = dict(
        common,
        kind="step.end",
        operation=dict(method=method, dispatch="returned"),
        fingerprint={"id": PRIVATE},
        fingerprint_read_us=us,
        duration_ms=ms,
        status="ok",
    )
    end.update(extra)
    return [start, end]


def collect(events):
    reads = FingerprintReads()
    profile = summarize(events, limit=1, fingerprints=reads)
    assert profile == summarize(events, limit=1)
    return reads.result(complete=not profile["unpaired_or_invalid"])


def test_one_browser_read_per_fresh_step_and_none_on_failure_or_store_hit(tmp_path):
    browser = Mock(spec=["click", "element_fingerprint"])
    browser.element_fingerprint.side_effect = [
        {},
        FingerprintFailure(),
        FingerprintFailure(invalid=True),
        {"tag": "button"},
    ]
    with EvidenceWriter(tmp_path, worker="") as writer:
        writer.emit("run.start")
        writer.emit("test.start", test="case")
        actions = Actions(
            browser,
            writer,
            "case",
            store=FingerprintStore(tmp_path / "store.json"),
            fingerprints="once",
        )
        for _ in range(5):
            actions.click(SAVE, "Save")
        browser.click.side_effect = AssertionError("disabled")
        with pytest.raises(StepFailed):
            actions.click(SAVE, "Fail")
        with actions.step("without a target"):
            pass
        writer.emit("test.end", test="case", status="failed")
        writer.emit("run.end", duration_ms=80)
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    ends = [e for e in events if e["kind"] == "step.end"]
    assert browser.click.call_count == 6 and browser.element_fingerprint.call_count == 4
    assert len(ends) == 7 and [e["status"] for e in ends] == ["ok"] * 5 + ["fail", "ok"]
    assert all(
        type(e["fingerprint_read_us"]) is int and e["fingerprint_read_us"] >= 0 for e in ends[:4]
    )
    assert all("fingerprint_read_us" not in e for e in ends[4:])
    assert ends[4]["fingerprint_kept"] == "stored"
    doc = timing.load(writer.run_dir, profile_limit=1)
    row = doc["fingerprint_reads"]
    assert row["complete"] and row["stored"] == 1 and row["n"] == 4
    assert row["ms"] == sum(e["fingerprint_read_us"] for e in ends[:4]) / 1000
    assert row["empty"] == 1 and row["errors"] == 2
    assert row["by_method"]["click"]["n"] == 4
    assert "fingerprint reads x4" in timing.render(doc)
    comparison = timing.compare(doc, doc)
    assert (
        comparison["before"]["fingerprint_reads"] == comparison["after"]["fingerprint_reads"] == row
    )
    assert timing.render(comparison).count("fingerprint reads x4") == 2
    older = dict(doc)
    del older["fingerprint_reads"]
    rendered = timing.render(timing.compare(older, doc))
    assert "after fingerprint reads x4" in rendered and "before fingerprint reads" not in rendered


def test_bound_table_snapshot_never_adds_a_diagnostic_read(tmp_path):
    browser = Mock(spec=["expect_table", "element_fingerprint"])
    with EvidenceWriter(tmp_path, worker="") as writer:
        actions = Actions(browser, writer, "case")
        op = actions._operation("expect_table")
        with actions.step("cells", SAVE, _operation=op):
            browser.expect_table.return_value = {"tag": "table", "text": ""}
            op.snapshot = op.invoke(browser.expect_table)
    browser.element_fingerprint.assert_not_called()
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    assert "fingerprint_read_us" not in events[-1]
    result = collect(events)
    assert (
        result["inline"] == 1 and result["n"] == 0 and result["ms"] is None and result["complete"]
    )


def test_sum_integer_microseconds_below_top_and_do_not_export_unknown_metadata():
    rows = pair("slow", method=PRIVATE, us=1000, ms=100)
    for i in range(1001):
        rows.extend(pair(str(i), us=2, ms=0))
    rows.extend(pair("gone", us=501, fingerprint=None, fingerprint_status="empty"))
    rows.extend(pair("error", us=310, fingerprint=None, fingerprint_status="error"))
    rows.extend(pair("invalid", us=460, fingerprint=None, fingerprint_status="invalid"))
    data = collect(rows)
    assert data["n"] == 1005 and data["ms"] == 4.273 and data["complete"]
    assert list(data["by_method"]) == ["click", "other"]
    assert data["by_method"]["click"] == dict(
        n=1004, ms=3.273, empty=1, empty_ms=0.501, errors=2, error_ms=0.77
    )
    text = " ".join(render_fingerprints(data, 1))
    assert "click x1004" in text and "other" not in text
    assert "empty 1 (0.501 ms)" in text and "errors 2 (0.770 ms)" in text
    assert PRIVATE not in text + json.dumps(data)


@pytest.mark.parametrize("bad", [True, False, None, 1.0, -1, 1051, 10**40, "30", [], {}])
def test_bad_clock_is_not_a_zero_cost_read(bad):
    result = collect(pair(us=bad))
    assert not result["complete"] and result["invalid"] == 1
    assert result["ms"] is None and result["n"] == 0 and not result["by_method"]


@pytest.mark.parametrize(
    "change",
    [
        dict(fingerprint_kept="stored"),
        dict(fingerprint_status="empty"),
        dict(fingerprint_status=[]),
        dict(fingerprint=None),
        dict(fingerprint=[]),
        dict(status="fail"),
        dict(proof_id="another"),
        dict(variant_id="another"),
        dict(operation={"method": "other", "dispatch": "returned"}),
        dict(operation={"method": "click", "dispatch": "raised"}),
        dict(operation=PRIVATE),
        dict(method="expect_table", fingerprint={"tag": "table"}),
    ],
)
def test_contradictory_evidence_is_not_assigned_to_a_method(change):
    row = collect(pair(**change))
    assert not row["complete"] and row["invalid"] == 1 and not row["by_method"]


@pytest.mark.parametrize("change", [dict(children=False), dict(depth=False)])
def test_boolean_depth_and_children_are_not_counts(change):
    start, end = pair(**change)
    reads = FingerprintReads()
    reads.add(start, end, 1, 0)
    row = reads.result(complete=True)
    assert row and row["invalid"] == 1 and not row["complete"]


@pytest.mark.parametrize("timed", [True, False])
def test_without_target_no_read_or_snapshot_is_allowed(timed):
    start, end = pair()
    start["target"] = None
    if not timed:
        del end["fingerprint_read_us"]
    assert collect([start, end])["invalid"] == 1


@pytest.mark.parametrize(
    "change",
    [
        dict(fingerprint=[]),
        dict(fingerprint_status="unknown"),
        dict(status="fail"),
        dict(status="fail", fingerprint=None, fingerprint_kept="stored"),
        dict(method="expect_table", fingerprint={"tag": "button"}),
    ],
)
def test_old_malformed_result_is_not_a_missing_duration(change):
    start, end = pair(**change)
    del end["fingerprint_read_us"]
    row = collect([start, end])
    assert row["invalid"] == 1 and row["unmeasured"] == 0 and not row["complete"]


def test_ties_have_stable_top_regardless_of_worker_order():
    a, b = pair("a"), pair("b", method="fill")
    for event in b:
        event["worker"] = "gw1"
    first, second = collect(a + b), collect(b + a)
    assert list(first["by_method"]) == list(second["by_method"]) == ["click", "fill"]
    assert render_fingerprints(first, 1) == render_fingerprints(second, 1)


@pytest.mark.parametrize("us,valid", [(1100, True), (1101, False)])
def test_child_time_cannot_be_charged_to_parent_read(us, valid):
    start, end = pair("parent", us=us, ms=4, children=1)
    child = pair("child", method="fill", us=750, ms=3)
    for event in child:
        event["depth"] = 1
    row = collect([start, *child, end])
    assert row["complete"] is valid and row["n"] == 1 + int(valid)
    assert row["by_method"]["fill"]["ms"] == 0.75
    assert ("click" in row["by_method"]) is valid


def test_missing_old_time_partial_run_and_measured_zero_remain_distinct():
    old = pair("old")
    del old[1]["fingerprint_read_us"]
    result = collect(old)
    assert result["unmeasured"] == 1 and not result["complete"] and result["ms"] is None
    assert "no measured reads" in " ".join(render_fingerprints(result, 3))
    assert "Partial fingerprint timing. Unmeasured 1, invalid 0" in " ".join(
        render_fingerprints(result, 3)
    )
    old[1]["fingerprint"] = None
    assert collect(old) == result
    zero = pair(us=0)
    assert collect(zero)["complete"] and collect(zero)["ms"] == 0
    partial = collect(zero + [pair("unfinished")[0]])
    assert not partial["complete"] and partial["n"] == 1
    assert not render_fingerprints(None, 5)
