"""Keep dialog disappearance diagnostic, bounded, and separate from proof of saving."""

import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from testence import pytest_plugin, timing
from testence.assurance import UI_CHECKS
from testence.dsl import Actions
from testence.dsl.steps import StepFailed
from testence.engine import Target, playwright_cdp, secondary_waits
from testence.engine.capabilities import Capability, UnsupportedCapability
from testence.evidence import EvidenceWriter
from testence.timing_aggregate import load_aggregate
from testence.timing_waits import render_waits, wait_row
from tests.test_text_wait_budget import Probe
from tests.test_visibility_probes import complete_wait_row, observed, payload

DIALOG = Target("css", "dialog[open]")


def adapter(legacy):
    engine = Mock()
    engine.capabilities.return_value = [Capability.DOM]
    engine.render_probe_due.return_value = True
    engine.element_fingerprint.return_value = {}
    if legacy:
        engine.expect_hidden = None
    return engine


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("context", [False, True])
def test_hidden_is_a_typed_observation_with_no_claim_or_extra_dispatch(tmp_path, legacy, context):
    engine = adapter(legacy)
    order = []
    engine.flush_render_probe.side_effect = lambda: order.append("render")
    method = engine.wait_while_visible if legacy else engine.expect_hidden
    method.side_effect = lambda _: order.append("wait")

    def fingerprint(target):
        assert target == DIALOG
        order.append("read")
        return {}

    engine.element_fingerprint.side_effect = fingerprint
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(engine, writer, "case")
        token = ex.record_browser_context() if context else None
        ex.expect_hidden(DIALOG, "custom intent")
    events = list(map(json.loads, writer.path.read_text(encoding="utf-8").splitlines()))
    assert not any(e["kind"] in ("assertion", "oracle") for e in events)
    start, end = [e for e in events if e["kind"] in ("step.start", "step.end")]
    assert order == ["render", "wait", "read"]
    engine.skip_render_probe.assert_not_called()
    if not legacy:
        engine.wait_while_visible.assert_not_called()
    method.assert_called_once_with(DIALOG)
    op = start["operation"]
    assert start["intent"] == "custom intent" and start["target"] == DIALOG.describe()
    assert op["method"] == "expect_hidden" and op["method"] not in UI_CHECKS
    assert op["producer"] == "testence.dsl.steps.Actions.expect_hidden"
    assert op["dispatch"] == "not_called" and op.get("browser_context") == token
    assert end["operation"] == dict(op, dispatch="returned")
    assert end["fingerprint_status"] == "empty" and end["status"] == "ok"


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("reason", ["soft", "failed", "unavailable", "broken"])
def test_failed_hidden_does_not_retry_or_claim_success(tmp_path, legacy, reason):
    engine = adapter(legacy)
    method = engine.wait_while_visible if legacy else engine.expect_hidden
    if reason == "unavailable":
        engine.capabilities.return_value = []
    method.side_effect = RuntimeError("closed") if reason == "broken" else AssertionError("visible")
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(engine, writer, "case")
        with pytest.raises(UnsupportedCapability if reason == "unavailable" else StepFailed):
            if reason == "failed":
                ex.expect_hidden(DIALOG)
            else:
                with ex.soft("check results"):
                    ex.expect_hidden(DIALOG)
    events = list(map(json.loads, writer.path.read_text(encoding="utf-8").splitlines()))
    (end,) = [e for e in events if e["kind"] == "step.end" and "operation" in e]
    assert end["status"] == "fail" and bool(end.get("soft")) == (reason == "soft")
    assert end["operation"]["dispatch"] == ("not_called" if reason == "unavailable" else "raised")
    assert method.call_count == int(reason != "unavailable")
    engine.element_fingerprint.assert_not_called()
    if not legacy:
        engine.wait_while_visible.assert_not_called()


class Hidden(Probe):
    def wait_for(self, *, state, timeout):
        assert state == "hidden"
        self.budgets.append(timeout)
        if self.ready is not None and self.now <= self.ready <= self.now + timeout:
            self.now = self.ready
            return
        self.now += timeout + self.overhead
        raise PlaywrightTimeout("dialog still visible")


@pytest.mark.parametrize(
    "ready,prefix",
    [
        (1, (0, 0, 0)),
        (102, (1, 100, 102000)),
        (280, (2, 200, 204000)),
        (400, (3, 300, 306000)),
        (590, (4, 550, 558000)),
        (1900, (9, 1800, 1818000)),
    ],
)
def test_hidden_windows_share_the_deadline_and_count_only_earlier_timeouts(
    monkeypatch, ready, prefix
):
    p = Hidden(monkeypatch, ready=ready, overhead=2)
    p.engine.expect_hidden(p.target, timeout_ms=2500)
    (entry,) = p.engine.wait_ledger()
    assert entry["hidden_probes"] == prefix and len(p.budgets) == 1 + prefix[0]
    assert "visibility_probes" not in entry and "state_probes" not in entry
    assert secondary_waits.summary(entry)["hidden_probes"] == prefix
    row = complete_wait_row([observed(payload(entry))])
    assert row["ok"] == dict(n=1, ms=ready)
    assert row["hidden_probes"]["calls"] == len(p.budgets)
    assert "deadlines" in row


@pytest.mark.parametrize("trace,budget", [(True, 1000), (False, 320)])
def test_short_and_traced_hidden_checks_stay_one_native_expectation(monkeypatch, trace, budget):
    p = Hidden(monkeypatch)
    p.engine._tracing = trace
    native = Mock()
    monkeypatch.setattr(playwright_cdp, "pw_expect", native)
    p.engine.expect_hidden(p.target, timeout_ms=budget)
    native.return_value.to_be_hidden.assert_called_once_with(timeout=budget)
    (entry,) = p.engine.wait_ledger()
    assert not p.budgets and entry["hidden_probes"] == (0, 0, 0)


@pytest.mark.parametrize("failure", ["strict", "timeout", "closed", "late", "rewrite"])
def test_failure_never_exports_intermediate_timeouts(monkeypatch, failure):
    p = Hidden(monkeypatch)

    def reply(*, state, timeout):
        p.budgets.append(timeout)
        if len(p.budgets) == 1 or failure == "timeout":
            p.now += timeout + 1
            raise PlaywrightTimeout("pending")
        if failure == "strict":
            raise Error("strict mode violation: multiple dialogs")
        if failure == "closed":
            raise Error("closed")
        if failure == "late":
            p.now = 1001

    monkeypatch.setattr(p, "wait_for", reply)
    if failure == "rewrite":
        monkeypatch.setattr(
            p.engine,
            "_response_rewrites",
            SimpleNamespace(check=Mock(side_effect=Error("rewrite"))),
        )
    with pytest.raises(Error if failure in ("closed", "rewrite") else AssertionError):
        p.engine.expect_hidden(p.target, timeout_ms=1000)
    if failure != "timeout":
        assert p.budgets == [100, 100]
    (entry,) = p.engine.wait_ledger()
    assert entry["ok"] is False and "hidden_probes" not in entry and "confirmation" not in entry
    assert "hidden_probes" not in secondary_waits.summary(entry)


HIDDEN = dict(
    op="expect_hidden", ok=True, ms=120.0, hidden_probes=(1, 100, 102000), detail="private"
)
VISIBLE = dict(op="expect_visible", ok=True, ms=120.0, visibility_probes=(1, 100, 102000))
TEXT = dict(op="expect_text", ok=True, ms=30.0, text_probes=(1, 15, 16000))


def test_mixed_workers_keep_separate_coverage_and_never_charge_time_twice():
    old = dict(op="expect_hidden", ok=True, ms=70.0)
    first = observed(payload(HIDDEN, VISIBLE, TEXT))
    second = observed(payload(secondary_waits.summary(HIDDEN), old))
    row = complete_wait_row([first, second])
    assert row["hidden_probes"] == dict(
        measured=2,
        unmeasured=1,
        repeated=2,
        calls=4,
        timeouts=2,
        requested_ms=200,
        elapsed_ms=204.0,
    )
    assert row["ok"] == dict(n=5, ms=460.0)
    assert row["visibility_probes"]["calls"] == row["text_probes"]["calls"] == 2
    assert "expect_hidden repeated reads in 2/2" in "\n".join(render_waits(row))
    assert "private" not in json.dumps(row)
    assert complete_wait_row([first])["hidden_probes"]["calls"] == 2
    assert wait_row([first, second], complete=False) is None


@pytest.mark.parametrize(
    "updates",
    [
        {"measured": True},
        {"repeated": 2},
        {"timeouts": True},
        {"timeouts": 2, "requested_ms": 350},
        {"timeouts": 4, "requested_ms": 400},
        {"timeouts": 10, "requested_ms": 2050},
        {"requested_ms": 15},
        {"requested_ms": 250},
        {"elapsed_us": 120100},
        {"elapsed_us": 0},
        {"extra": "private"},
    ],
)
def test_bad_hidden_schedule_only_invalidates_its_own_metric(updates):
    event = payload(HIDDEN, VISIBLE, TEXT)
    good = observed(event)
    event["by_op"]["expect_hidden"]["hidden_probes"].update(updates)
    bad = observed(event)
    for pair in ([good, bad], [bad, good]):
        row = complete_wait_row(pair)
        assert "hidden_probes" not in row and "private" not in json.dumps(row)
        assert row["visibility_probes"]["calls"] == row["text_probes"]["calls"] == 4
        assert row["ok"] == dict(n=6, ms=540.0)


def test_wrong_operation_cannot_contribute_valid_looking_metadata():
    event = payload(HIDDEN, VISIBLE)
    visible = event["by_op"]["expect_visible"]
    visible["hidden_probes"] = event["by_op"]["expect_hidden"]["hidden_probes"]
    row = complete_wait_row([observed(event)])
    assert "hidden_probes" not in row and row["visibility_probes"]["measured"] == 1
    assert "hidden_probes" not in secondary_waits.summary(dict(HIDDEN, op="expect_visible"))


@pytest.mark.parametrize("outcome", ["ok", "failed", "unknown"])
@pytest.mark.parametrize(
    "key, value",
    [("ms", True), ("ms", 1.01), ("ms", "1"), ("ms", 2), ("n", True), ("n", 1.0), ("n", 2)],
)
def test_single_outcome_never_bypasses_group_validation(outcome, key, value):
    entry = dict(
        op="expect_hidden", ms=1.0, ok={"ok": True, "failed": False, "unknown": None}[outcome]
    )
    event = payload(entry)
    assert complete_wait_row([observed(event)])[outcome] == {"n": 1, "ms": 1.0}
    event["by_op"]["expect_hidden"][key] = value
    assert wait_row([observed(event)], complete=True) is None


def test_hidden_metrics_reach_timing_and_aggregate_without_the_selector(tmp_path, monkeypatch):
    monkeypatch.setattr(pytest_plugin, "_RUN_WAITS", [])
    p = Hidden(monkeypatch, ready=230, overhead=4)
    p.engine.expect_hidden(p.target, timeout_ms=1000)
    (entry,) = p.engine.wait_ledger()
    with EvidenceWriter(tmp_path, run_id="hidden", worker="") as writer:
        writer.emit("run.start")
        for label, wait in (("primary", entry), ("secondary", secondary_waits.summary(entry))):
            writer.emit("test.start", test=label)
            pytest_plugin._emit_waits(writer, label, [wait], time.perf_counter())
            writer.emit("test.end", test=label, status="passed", duration_ms=500)
        writer.emit("run.end", duration_ms=1000)
    report = timing.load(writer.run_dir)
    row = report["wait_outcomes"]
    assert row == load_aggregate(writer.run_dir)["wait_outcomes"]
    assert row["hidden_probes"] == dict(
        measured=2,
        unmeasured=0,
        repeated=2,
        calls=6,
        timeouts=4,
        requested_ms=400,
        elapsed_ms=416.0,
    )
    assert "testid" not in json.dumps(row)
    assert "expect_hidden repeated reads in 2/2" in timing.render(report)
    assert all(t["wait_outcomes"]["hidden_probes"]["calls"] == 3 for t in report["by_test"])
