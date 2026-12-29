"""Exercise the diagnostic verdict independently of the host's HTTP environment."""

from __future__ import annotations

import json
import sys
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from bench import loopback_integrity as lab
from bench import session_scale


@pytest.fixture
def sample(monkeypatch):
    # These are inputs to the diagnostic only. No UI run is claimed or generated.
    body = lab.document(3)
    direct = Mock(status=200)
    direct.read.return_value = body
    conn = Mock()
    conn.getresponse.return_value = direct
    monkeypatch.setattr(lab, "HTTPConnection", lambda *a, **kw: conn)
    traffic = lab.Traffic(served=2, allowed=1)

    def serve(expected, counts):
        assert expected == body
        counts.__dict__.update(vars(traffic))
        return nullcontext(1234)

    monkeypatch.setattr(lab, "serve", serve)
    browser = Mock()
    context = browser.new_context.return_value
    page = context.new_page.return_value
    page.url = "http://127.0.0.1:1234/probe"
    response = Mock(status=200, url=page.url)
    response.body.return_value = body
    page.goto.return_value = response
    page.content.return_value = body.decode()
    page.locator.side_effect = lambda name: Mock(count=lambda: {"script": 0, "button": 3}[name])
    return browser, direct, response, page, traffic


def test_exact_bytes_and_dom_require_both_readers(sample):
    browser, direct, response, page, _ = sample
    row = lab.probe(browser, 3)
    assert row["checks"] == dict(direct=True, browser=True, dom=True, requests=True)
    direct.read.assert_called_once()
    response.body.assert_called_once()
    page.goto.assert_called_once_with(page.url)
    browser.new_context.assert_called_once_with(java_script_enabled=False, service_workers="block")
    browser.new_context.return_value.close.assert_called_once()


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("same_length", "browser"),
        ("direct_bytes", "direct"),
        ("direct_status", "direct"),
        ("page_status", "browser"),
        ("destination", "browser"),
        ("dom_only", "dom"),
        ("script", "dom"),
        ("extra", "requests"),
        ("missing", "requests"),
        ("unobserved", "requests"),
    ],
)
def test_one_bad_signal_fails_even_with_matching_buttons(sample, fault, reason):
    browser, direct, response, page, traffic = sample
    if fault == "same_length":
        response.body.return_value = lab.document(3).replace(b"Item 1", b"Item 9")
    elif fault == "direct_bytes":
        direct.read.return_value = b"private-marker"
    elif fault == "direct_status":
        direct.status = 503
    elif fault == "page_status":
        response.status = 404
    elif fault == "destination":
        response.url = "private-marker"
    elif fault == "dom_only":
        page.content.return_value = lab.document(3).decode().replace("Item 1", "private-marker")
    elif fault == "script":
        page.locator.side_effect = lambda name: Mock(count=lambda: 1 if name == "script" else 3)
    elif fault == "extra":
        traffic.blocked += 1
    elif fault == "missing":
        traffic.served -= 1
    elif fault == "unobserved":
        traffic.allowed = 0
    row = lab.probe(browser, 3)
    assert [k for k, v in row["checks"].items() if not v] == [reason]
    assert row["buttons"] == 3 and "private-marker" not in json.dumps(row)


def test_only_first_navigation_may_reach_the_server():
    traffic = lab.Traffic()
    url = "http://127.0.0.1:1234/probe"
    for target, method, kind, nav, allow in [
        (url + "?other", "GET", "document", True, False),
        (url, "POST", "document", True, False),
        (url, "GET", "script", False, False),
        (url, "GET", "document", False, False),
        (url, "GET", "document", True, True),
        (url, "GET", "document", True, False),
    ]:
        route = Mock()
        route.request = Mock(url=target, method=method, resource_type=kind)
        route.request.is_navigation_request.return_value = nav
        lab.guard(route, url, traffic)
        assert route.continue_.call_count == int(allow)
        assert route.abort.call_count == int(not allow)
    assert traffic == lab.Traffic(allowed=1, blocked=5)


def test_missing_response_is_incomplete_and_closes_context(sample):
    browser, _, _, page, _ = sample
    page.goto.return_value = None
    with pytest.raises(RuntimeError, match="Missing document"):
        lab.probe(browser, 3)
    browser.new_context.return_value.close.assert_called_once()


@pytest.mark.parametrize(
    "fault,code,status",
    [
        ("none", 0, "ok"),
        ("incomplete", 2, "mismatch"),
        ("changed", 2, "mismatch"),
        ("reverse", 1, "error"),
        ("duplicate", 1, "error"),
        ("exception", 1, "error"),
        ("close", 1, "error"),
    ],
)
def test_status_is_fail_closed_and_error_text_is_private(monkeypatch, capsys, fault, code, status):
    pw = Mock()
    browser = pw.chromium.launch.return_value
    monkeypatch.setattr(lab, "sync_playwright", lambda: nullcontext(pw))

    def probe(_, size):
        if fault == "exception" and size == 1000:
            raise OSError("private-marker")
        checks = dict(direct=True, browser=True, dom=True, requests=True)
        if fault == "incomplete":
            del checks["browser"]
        if fault == "changed" and size == 3:
            checks["browser"] = False
        if fault == "reverse":
            size = 1003 - size
        if fault == "duplicate":
            size = 3
        return dict(size=size, checks=checks)

    if fault == "close":
        browser.close.side_effect = RuntimeError("private-marker")
    monkeypatch.setattr(lab, "probe", probe)
    assert lab.check("chromium") == code
    out, err = capsys.readouterr()
    assert json.loads(out)["status"] == status
    assert "private-marker" not in out + err
    browser.close.assert_called_once()


@pytest.mark.parametrize("status", [1, 2])
def test_failure_stops_before_run_creation(tmp_path, monkeypatch, status):
    out = tmp_path / "run"
    check = Mock(return_value=status)
    monkeypatch.setattr(lab, "check", check)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "session_scale",
            "--out",
            str(out),
            "--check-integrity",
            "--channel",
            "chromium-headless-shell",
        ],
    )
    with pytest.raises(SystemExit) as exc:
        session_scale.main()
    assert exc.value.code == status and not out.exists()
    check.assert_called_once_with("chromium-headless-shell")


@pytest.mark.parametrize("enabled", [False, True])
def test_default_and_passing_preflight_keep_the_same_benchmark(tmp_path, monkeypatch, enabled):
    out = tmp_path / "run"
    check = Mock(return_value=0)
    measure = Mock()
    monkeypatch.setattr(lab, "check", check)
    monkeypatch.setattr(session_scale, "measure", measure)
    monkeypatch.setattr(
        sys,
        "argv",
        ["session_scale", "--out", str(out), *(["--check-integrity"] if enabled else [])],
    )
    session_scale.main()
    assert check.call_count == int(enabled)
    if enabled:
        check.assert_called_once_with("chromium")
    measure.assert_called_once()
    assert measure.call_args.args[1] == out.resolve() and out.is_dir()
