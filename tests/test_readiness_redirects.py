"""An HTTP 200 at a login form cannot establish readiness for another page."""

from __future__ import annotations

import json
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler
from io import BytesIO

import pytest

from testence.cli import main
from testence.contracts import load_plan, validate_document
from testence.loopback import LoopbackHTTPServer
from testence.readiness import ReadinessError, check_plan_bindings, prepare_plan

START = "/start?tenant=private"
FINAL = "/cart?owner=private"
MOVES = [{"status": 302, "target": "/step"}, {"status": 307, "target": FINAL}]


@pytest.fixture(scope="module")
def server():
    routes, hits = {}, []

    class Target(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            reply = routes.get(self.path, (200, b'{"ok":true}'))
            code, payload = reply() if callable(reply) else reply
            self.send_response(code)
            if isinstance(payload, list):
                for location in payload:
                    self.send_header("Location", location)
            self.end_headers()
            if isinstance(payload, bytes):
                self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with LoopbackHTTPServer(("127.0.0.1", 0), Target) as http:
        t = threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.02})
        t.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}", routes, hits
        finally:
            http.shutdown()
            t.join()


@pytest.fixture
def site(tmp_path, server):
    origin, routes, hits = server
    routes.clear()
    hits.clear()
    plan = {
        "schema": "testence/planspec/2",
        "project_id": "redirect",
        "id": "session",
        "title": "Session",
        "claims": [{"id": "cart", "statement": "Cart", "oracles": ["ui"]}],
        "assertions": [{"id": "row", "claim_id": "cart", "oracle": "ui"}],
        "scenarios": [{"id": "checkout", "title": "Order", "claims": ["cart"]}],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")

    def configure(*rules):
        checks = [
            dict({"id": f"c{i}", "type": "http", "path": START}, **rule)
            for i, rule in enumerate(rules)
        ]
        settings = {
            "project_id": "redirect",
            "base_url": origin,
            "readiness": {
                "schema": "testence/readiness/1",
                "checks": checks,
                "scenarios": {"checkout": [c["id"] for c in checks]},
            },
        }
        (tmp_path / "testence.json").write_text(json.dumps(settings), encoding="utf-8")
        return path

    return configure, routes, hits


def observe(plan, ready, workers=1):
    report = prepare_plan(plan, plan.parent, http_workers=workers)
    validate_document(report, "readiness-report.schema.json")
    assert report["status"] == ("ready" if ready else "blocked")
    assert "private" not in json.dumps(report)
    return report["checks"]


@pytest.mark.parametrize("kind", ["login", "back", "query", "same", "port"])
@pytest.mark.parametrize("cap", [False, True])
def test_unapproved_redirects_are_not_readiness(site, kind, cap):
    configure, routes, hits = site
    options = {"connect_timeout_ms": 1000} if cap else {}
    if kind == "port":
        # A second local server, same hostname and a different port.
        with LoopbackHTTPServer(("127.0.0.1", 0), server_handler(hits)) as other:
            routes[START] = (302, [f"http://127.0.0.1:{other.server_port}/foreign-private"])
            thread = threading.Thread(target=other.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            try:
                checks = observe(configure(options), False)
                assert "another origin" in checks[0]["detail"]
                hits.clear()
                checks = observe(configure({**options, "redirects": []}), False)
                assert hits == [START]
                assert "another origin" in checks[0]["detail"]
            finally:
                other.shutdown()
                thread.join()
        return
    if kind == "back":
        routes[START] = lambda: (302, ["/bounce"]) if hits.count(START) == 1 else (200, b"ok")
        routes["/bounce"] = (302, [START])
    elif kind == "same":
        routes[START] = lambda: (302, [START]) if hits.count(START) == 1 else (200, b"ok")
    else:
        routes[START] = (302, ["/login-private" if kind == "login" else "?tenant=other"])
    checks = observe(configure(options), False)
    assert "redirect" in checks[0]["detail"] and len(hits) > 1
    hits.clear()
    checks = observe(configure({**options, "redirects": []}), False)
    assert "redirect" in checks[0]["detail"] and hits == [START]


def server_handler(hits):
    class Foreign(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    return Foreign


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("cap", [False, True])
def test_reviewed_exact_moves_still_need_the_expected_response(site, server, code, cap):
    configure, routes, hits = site
    origin, _, _ = server
    rules = {
        "redirects": [{"status": code, "target": "/step"}, MOVES[1]],
        "json_pointer": "/ok",
        "equals": True,
    }
    if cap:
        rules["connect_timeout_ms"] = 500
    routes[START] = (code, ["step"])
    routes["/step"] = (307, [origin + FINAL])
    path = configure(rules)
    for payload, ready in [(b'{"ok":true}', True), (b'{"ok":1}', False), (b'{"ok":true}', True)]:
        routes[FINAL] = (200, payload)
        hits.clear()
        observe(path, ready)
        assert hits == [START, "/step", FINAL]


@pytest.mark.parametrize(
    "first,second,count",
    [
        ((200, b"ok"), None, 1),
        ((303, ["/step"]), None, 1),
        ((302, ["/step", "/other"]), None, 1),
        ((302, []), None, 1),
        ((302, ["/step#private"]), None, 1),
        ((302, ["/step"]), (200, b"ok"), 2),
        ((302, ["/step"]), (307, ["/cart?owner=other"]), 2),
        ((302, ["/step"]), (307, [START]), 2),
        ((302, ["/step"]), (307, [FINAL]), 3),
    ],
)
def test_wrong_or_incomplete_chain_stops_before_unexpected_target(site, first, second, count):
    configure, routes, hits = site
    routes[START] = first
    if second:
        routes["/step"] = second
    routes[FINAL] = (301, ["/extra-private"])
    checks = observe(configure({"redirects": MOVES}), False)
    assert "redirect" in checks[0]["detail"]
    assert hits == [START, "/step", FINAL][:count]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        False,
        "none",
        ["foo"],
        [{}],
        [{"status": 200, "target": "/ok"}],
        [{"status": 302.0, "target": "/ok"}],
        [{"status": 302, "target": "/ok", "extra": False}],
        *[
            [{"status": 302, "target": target}]
            for target in (
                "relative",
                "//elsewhere",
                "/path#fragment",
                "/with space",
                "/a/../b",
                "/a\\b",
                "/a\nb",
                START,
                None,
            )
        ],
        MOVES + MOVES,
        [{"status": 302, "target": f"/{n}"} for n in range(11)],
    ],
)
def test_invalid_redirect_contract_is_rejected_offline(site, bad):
    configure, _, hits = site
    plan = configure({}, {"redirects": bad})
    with pytest.raises(ReadinessError, match=r"c1.redirects"):
        check_plan_bindings(load_plan(plan), plan.parent)
    with pytest.raises(ReadinessError, match=r"c1.redirects"):
        prepare_plan(plan, plan.parent)
    assert not hits


def test_changed_expected_chain_invalidates_review_before_io(site, capsys):
    configure, _, hits = site
    plan = configure({"redirects": MOVES})
    draft = check_plan_bindings(load_plan(plan), plan.parent, draft=True)
    plan.write_text(json.dumps({**json.loads(plan.read_text()), **draft}), encoding="utf-8")
    config = plan.parent / "testence.json"
    settings = json.loads(config.read_text())
    settings["readiness"]["checks"][0]["redirects"][1]["target"] = "/other-private"
    config.write_text(json.dumps(settings), encoding="utf-8")
    assert main(["plan", "prepare", str(plan), "--project", str(plan.parent)]) == 2
    err = capsys.readouterr().err
    assert "definition changed: c0" in err and "private" not in err
    assert hits == []


def test_parallel_checks_have_independent_move_counts_and_final_status(site):
    configure, routes, hits = site
    routes[START] = (302, ["/step"])
    routes["/step"] = (307, [FINAL])
    routes[FINAL] = (404, b"missing")
    path = configure({"redirects": MOVES}, {"redirects": MOVES, "status": 404}, {"redirects": []})
    checks = observe(path, False, workers=2)
    assert [c["ok"] for c in checks] == [False, True, False]
    assert Counter(hits) == {START: 3, "/step": 2, FINAL: 2}
    assert "404" in checks[0]["detail"]


def test_final_location_in_custom_response_must_match(site, monkeypatch):
    class Reply(BytesIO):
        status = 200
        url = "http://127.0.0.1:1/login-private"

    configure, _, _ = site
    reply = Reply(b"")

    def request(req, **kwargs):
        reply.url = req.full_url.split("/start")[0] + "/login-private"
        return reply

    monkeypatch.setattr("urllib.request.urlopen", request)
    observe(configure({}), False)
    assert reply.closed


def test_plain_http_does_not_build_a_tls_store(site, monkeypatch):
    import ssl

    configure, routes, hits = site
    builds = []
    original = ssl._create_default_https_context

    def trace(*args, **kwargs):
        builds.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(ssl, "_create_default_https_context", trace)
    routes[START] = (302, ["/step"])
    routes["/step"] = (307, [FINAL])
    observe(configure({"redirects": MOVES}), True)
    assert hits == [START, "/step", FINAL]
    assert builds == []


def test_strict_tls_uses_default_verification_and_original_timeouts(site, monkeypatch):
    import ssl

    configure, _, _ = site
    seen = []

    class Socket:
        def settimeout(self, timeout):
            seen.append(("timeout", timeout))

        def setsockopt(self, *args):
            pass

        def close(self):
            pass

    def connect(address, timeout, source):
        seen.append(("connect", timeout))
        return Socket()

    def tls(self, sock, *, server_hostname):
        seen.append(("tls", self.check_hostname, self.verify_mode, server_hostname))
        raise ssl.SSLError("synthetic stop")

    monkeypatch.setattr("socket.create_connection", connect)
    monkeypatch.setattr("ssl.SSLContext.wrap_socket", tls)
    monkeypatch.setattr("urllib.request.getproxies", lambda: {})
    path = configure({"redirects": [], "timeout_ms": 3200, "path": "https://127.0.0.1:8080/probe"})
    observe(path, False)
    assert seen == [("connect", 3.2), ("tls", True, ssl.CERT_REQUIRED, "127.0.0.1")]


def test_authorized_hop_does_not_inherit_initial_tcp_cap(site, monkeypatch):
    import socket

    configure, routes, hits = site
    routes[START] = (302, ["/step"])
    routes["/step"] = (307, [FINAL])
    old = socket.create_connection
    limits = []

    def record(address, timeout, source):
        limits.append(timeout)
        return old(address, timeout, source)

    monkeypatch.setattr("socket.create_connection", record)
    observe(configure({"redirects": MOVES, "connect_timeout_ms": 250, "timeout_ms": 4300}), True)
    assert hits == [START, "/step", FINAL]
    assert limits == [0.25, 4.3, 4.3]
