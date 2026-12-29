from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

from testence.dsl.steps import Actions
from testence.engine import NetRecord
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence.writer import EvidenceWriter
from testence.signals import NetworkSignals

URL = "http://127.0.0.1:8080/api/events"


def request(status, *, url=URL, failure=None, mocked=False, method="POST"):
    return NetRecord(
        method,
        url,
        status,
        time.monotonic() * 1000,
        None,
        request_body="PRIVATE-REQUEST",
        response_body="PRIVATE-RESPONSE",
        failure=failure,
        mocked=mocked,
    )


def test_same_url_across_roles_keeps_request_start_and_masks_data(tmp_path):
    a, b = [], [request(422)]
    first = SimpleNamespace(network_log=lambda: a)
    second = SimpleNamespace(network_log=lambda: b)
    writer = EvidenceWriter(tmp_path)
    ex = Actions(first, writer, "case")
    signals = NetworkSignals({URL: "events"})
    try:
        with signals.watch("operator", first), signals.watch("guest", second):
            with signals.step(ex, "send"):
                a.append(request(202))
                b.append(request(401))
            ex.engine = second
            with signals.step(ex, "send"):
                late = request(None, url=URL + "?token=PRIVATE-VALUE")
                b.append(late)
            with signals.step(ex, "next"):
                late.status = 422
                b.append(
                    request(400, url="https://other.invalid/private#PRIVATE", method="PRIVATE")
                )
                b.append(request(None, failure="PRIVATE-FAILURE"))
                b.append(request(404, mocked=True))
                b.append(request(None))
    finally:
        writer.close()
    report = signals.report()
    assert "PRIVATE" not in json.dumps(report)
    assert "http://" not in json.dumps(report) and "other.invalid" not in json.dumps(report)
    assert report["roles"]["operator"] == {"observed": 1, "issues": [], "limit_hits": None}
    issues = report["roles"]["guest"]["issues"]
    assert len(issues) == 6
    assert issues[0]["step"] is None and issues[0]["status"] == 401
    assert issues[1] == {
        "step": "guest.send",
        "method": "POST",
        "route": "events",
        "status": 422,
        "state": "http",
        "mocked": False,
    }
    assert issues[2]["route"] is None and issues[2]["method"] == "OTHER"
    assert issues[3]["state"] == "failed" and issues[3]["step"] == "guest.next"
    assert issues[4]["mocked"] and issues[5]["state"] == "pending"
    events = [json.loads(line) for line in writer.path.read_text(encoding="utf-8").splitlines()]
    assert [row["intent"] for row in events if row["kind"] == "step.start"] == [
        "operator.send",
        "guest.send",
        "guest.next",
    ]


def test_watch_survives_failure_and_context_teardown(tmp_path):
    engine = PlaywrightCdpEngine()
    writer = EvidenceWriter(tmp_path)
    ex = Actions(engine, writer, "case")
    signals = NetworkSignals({URL: "batch"})
    try:
        with pytest.raises(Exception, match="broken"):
            with signals.watch("guest", engine), signals.step(ex, "reject"):
                engine._net.append(request(422))
                engine._capture_omissions.update(
                    network_record_cap=1, network_byte_cap=2, request_body_policy=6
                )
                raise ValueError("broken")
    finally:
        writer.close()
        engine.reset_taps()
    summary = signals.report()["roles"]["guest"]
    assert summary["issues"][0]["step"] == "guest.reject"
    assert summary["limit_hits"] == 3
    assert engine.network_limit_hits() == 0


def test_ambiguous_role_or_step_fails_closed(tmp_path):
    writer = EvidenceWriter(tmp_path)
    engine = SimpleNamespace(network_log=lambda: [])
    ex = Actions(engine, writer, "case")
    signals = NetworkSignals({})
    try:
        with pytest.raises(ValueError), signals.step(ex, "send"):
            pass
        with signals.watch("guest", engine):
            with pytest.raises(ValueError), signals.watch("other", engine):
                pass
            with pytest.raises(ValueError), signals.watch("guest", SimpleNamespace()):
                pass
            with pytest.raises(RuntimeError):
                signals.report()
            with signals.step(ex, "send"):
                with pytest.raises(ValueError), signals.step(ex, "nested"):
                    pass
            with pytest.raises(ValueError), signals.step(ex, "send"):
                pass
        with pytest.raises(ValueError), signals.watch("guest", engine):
            pass
    finally:
        writer.close()


@pytest.mark.parametrize(
    "route", [URL + "?secret", URL + "#secret", "/relative", "http://user@site/path", "file:///tmp"]
)
def test_routes_require_exact_safe_addresses(route):
    with pytest.raises(ValueError):
        NetworkSignals({route: "example"})


@pytest.mark.parametrize("label", ["", "a b", "a/b", "a@b", "3", "a" * 64])
def test_dynamic_labels_rejected(label):
    with pytest.raises(ValueError):
        NetworkSignals({URL: label})


def test_no_false_clean_report_for_route_excluded_by_api_prefix():
    signals = NetworkSignals({"http://127.0.0.1/events": "batch"})
    with (
        pytest.raises(ValueError, match="capture prefix"),
        signals.watch("guest", PlaywrightCdpEngine()),
    ):
        pytest.fail("route outside the network filter")


@pytest.mark.parametrize("broken", ["log", "limit", "metadata"])
def test_capture_error_is_not_a_clean_report_or_a_replacement_failure(broken):
    def network_log():
        if broken == "log":
            raise RuntimeError("PRIVATE")
        return [request(422, mocked="PRIVATE" if broken == "metadata" else False)]

    engine = SimpleNamespace(network_log=network_log, network_limit_hits=lambda: "PRIVATE")
    signals = NetworkSignals({})
    with pytest.raises(AssertionError, match="UI defect"), signals.watch("guest", engine):
        raise AssertionError("UI defect")
    assert signals.report()["roles"]["guest"] == {
        "capture_error": True,
        "observed": None,
        "limit_hits": None,
        "issues": None,
    }


@pytest.mark.parametrize("with_mark", [True, False])
def test_one_clock_tick_preserves_request_order_and_step_boundaries(
    tmp_path, monkeypatch, with_mark
):
    from testence import signals

    monkeypatch.setattr(signals, "time", SimpleNamespace(monotonic=lambda: 1.0))
    log = []
    snapshots = []

    def add(status):
        row = request(status)
        row.started_ms = 1000
        log.append(row)
        return row

    def snapshot():
        snapshots.append(len(log))
        return list(log)

    engine = SimpleNamespace(network_log=snapshot)
    if with_mark:
        engine.net_mark = lambda: len(log)
    watch = NetworkSignals({URL: "batch"})
    add(400)
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(engine, writer, "case")
        with watch.watch("guest", engine):
            add(401)
            with watch.step(ex, "first"):
                late = add(None)
            add(403)
            with watch.step(ex, "empty"):
                pass
            with watch.step(ex, "last"):
                late.status = 402
                add(404)
            add(405)
    role = watch.report()["roles"]["guest"]
    assert role["observed"] == 5
    assert [(r["status"], r["step"]) for r in role["issues"]] == [
        (401, None),
        (402, "guest.first"),
        (403, None),
        (404, "guest.last"),
        (405, None),
    ]
    if with_mark:
        assert snapshots == [6]


@pytest.mark.parametrize("bad", [None, False, -1])
def test_broken_step_position_keeps_original_failure(tmp_path, bad):
    marks = iter([0, 0, bad])
    engine = SimpleNamespace(network_log=lambda: [], net_mark=lambda: next(marks))
    watch = NetworkSignals({})
    with EvidenceWriter(tmp_path) as writer:
        ex = Actions(engine, writer, "case")
        with (
            pytest.raises(Exception, match="visible defect"),
            watch.watch("guest", engine),
            watch.step(ex, "submit"),
        ):
            raise ValueError("visible defect")
    role = watch.report()["roles"]["guest"]
    assert role["capture_error"] and role["issues"] is None
