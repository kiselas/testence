"""A change in network evidence cannot earn a suite speed percentage."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from testence.evidence.reconcile import reconcile_events
from testence.metrics import read_raw_run
from testence.timing_workload import comparison, describe, render_comparison
from tests.test_timing_workload import write_run


@pytest.fixture
def scenario(tmp_path):
    raw = read_raw_run(write_run(tmp_path, "same"))
    events = reconcile_events(raw)

    def report(extra, ms=1000):
        rows = []
        for event in events:
            if event["kind"] == "test.end":
                for patch in extra.get(event["variant_id"], []):
                    base = {
                        key: event[key]
                        for key in (
                            "test",
                            "nodeid",
                            "project_id",
                            "case_id",
                            "variant_id",
                            "attempt_id",
                            "proof_id",
                            "worker",
                        )
                        if key in event
                    }
                    rows.append({**base, **patch})
            rows.append(event)
        return {"workload": describe(raw, rows), "wall_ms": ms}

    return report


def write(**fields):
    return {"method": "POST", "path": "/secret/{id}", "mocked": False, "status": 201, **fields}


def net(*writes, **fields):
    return {"kind": "net", "mutations": list(writes), "reads": [], "bodies": False, **fields}


def wait(name="wait_for_response", outcome="ok", n=1, ms=5):
    return {
        "kind": "test.waits",
        "ops": n,
        "waited_ms": ms,
        "by_op": {name: {"n": n, "ms": ms, "outcomes": {outcome: {"n": n, "ms": ms}}}},
    }


def mock(**fields):
    return {"kind": "network.mocked", "outcome": "201", "pattern": "secret-pattern", **fields}


def gate(**fields):
    return {
        "kind": "websocket.gated",
        "action": "summary",
        "dropped": 1,
        "sockets": 1,
        "delivered": 2,
        **fields,
    }


def test_only_network_shape_and_counts_are_compared(scenario):
    before = [net(write()), wait(), mock(), gate()]
    after = deepcopy(before)
    after[0]["reads"] = [{"method": "GET", "path": "/pulse", "n": 45}]
    after[1] = wait(ms=1)
    result = comparison(scenario({"0": before}), scenario({"0": after}, 700))
    assert result["wall_change_pct"] == -30
    assert result["before"]["browser_writes"] == result["after"]["network_waits"] == 1
    assert result["before"]["network_interventions"] == 2
    text = "\n".join(render_comparison(result))
    assert "browser writes 1 -> 1" in text
    assert "secret" not in text + json.dumps(result)


@pytest.mark.parametrize(
    "event", [net(write()), mock(), gate(), wait(), wait("wait_for_request"), wait("wait_for_ws")]
)
def test_network_work_cannot_move_to_another_variant_or_disappear(scenario, event):
    original = scenario({"0": [event]})
    for new in ({}, {"1": [event]}):
        result = comparison(original, scenario(new, 500))
        assert not result["before"]["issues"] and not result["after"]["issues"]
        assert result["differences"] == ["network"] and result["wall_change_pct"] is None
        assert "withheld" in "\n".join(render_comparison(result))


@pytest.mark.parametrize(
    "one,two",
    [
        (net(write()), net(write(mocked=True))),
        (net(write()), net(write(method="PUT"))),
        (net(write()), net(write(path="/other"))),
        (net(write()), net(write(status=409))),
        (net(write()), net(write(status=None, failure="aborted"))),
        (net(write()), net(write(), write())),
        (net(write(), write(status=409)), net(write(status=409), write())),
        (wait(), wait("wait_for_request")),
        (wait(), wait(outcome="failed")),
        (wait("wait_for_ws"), wait("wait_for_ws", outcome="failed")),
        (wait(), wait(n=2)),
        (mock(), mock(outcome="abort")),
        (mock(), mock(source="native", method="POST")),
        (gate(), gate(dropped=2)),
        (gate(), gate(delivered=1)),
        (gate(), gate(sockets=2)),
    ],
)
def test_network_differences_detected_even_with_equal_global_counts(scenario, one, two):
    result = comparison(scenario({"0": [one], "1": [two]}), scenario({"0": [two], "1": [one]}, 700))
    assert result["differences"] == ["network"] and result["wall_change_pct"] is None
    assert not result["before"]["issues"] and not result["after"]["issues"]


@pytest.mark.parametrize(
    "event,issue",
    [
        (net(write(), capture_incomplete=True), "incomplete_network_capture"),
        (net(write(), capture_incomplete=0), "incomplete_network_capture"),
        (net(*[write()] * 40), "network_write_limit"),
        (net(*[write()] * 41), "invalid_network_writes"),
        (net({"method": "POST", "path": "/p", "status": 200}), "unknown_network_mock_origin"),
        (net(write(mocked=0)), "invalid_network_writes"),
        (net(write(status=None)), "invalid_network_writes"),
        (net(write(status=True)), "invalid_network_writes"),
        (net(write(failure="aborted")), "invalid_network_writes"),
        (net(write(method="GET")), "invalid_network_writes"),
        (net(write(path=[])), "invalid_network_writes"),
        (net(None), "invalid_network_writes"),
        (net(write(), proof_id="wrong"), "invalid_network_owner"),
        (net(write(), test="other"), "invalid_network_owner"),
        (net(write(), worker="gw7"), "invalid_network_owner"),
        (mock(method=[]), "invalid_network_marker"),
        (mock(attempt_id="other"), "invalid_network_owner"),
        (gate(dropped=True), "invalid_network_marker"),
        (gate(sockets=-1), "invalid_network_marker"),
        (wait(outcome="unknown"), "unknown_network_wait_outcome"),
        (dict(wait(), ops=2), "invalid_network_waits"),
        (dict(wait(), waited_ms=1), "invalid_network_waits"),
        (dict(wait(), case_id="other"), "invalid_network_owner"),
    ],
)
def test_network_damage_never_earns_a_percentage_against_itself(scenario, event, issue):
    a = scenario({"0": [event]})
    assert issue in a["workload"]["issues"]
    assert comparison(a, a)["wall_change_pct"] is None


@pytest.mark.parametrize("event", [net(write()), wait()])
def test_duplicate_network_summaries_are_ambiguous(scenario, event):
    report = scenario({"0": [event, event]})
    assert "duplicate_network_summary" in report["workload"]["issues"]
    assert comparison(report, report)["wall_change_pct"] is None


@pytest.mark.parametrize("bad", [None, 0, -1, True, float("inf"), float("nan")])
def test_wall_change_requires_real_positive_wall_times_on_both_sides(scenario, bad):
    good = scenario({})
    damaged = scenario({}, bad)
    for a, b in [(good, damaged), (damaged, good)]:
        result = comparison(a, b)
        assert result["wall_change_pct"] is None and "wall_ms" in result["differences"]


def test_legacy_report_without_network_signature_is_not_comparable(scenario):
    report = scenario({})
    del report["workload"]["network"]
    assert comparison(report, report)["differences"] == ["network"]
    assert comparison(report, report)["wall_change_pct"] is None
