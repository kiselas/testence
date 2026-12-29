"""An HTTP 204 can prove a deletion only with a real transition on the same item."""

import ast
import json
import threading
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence import oracle_suggest
from testence.api import ApiClient, Response
from testence.dsl import Actions
from testence.engine import NetRecord, Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.loopback import LoopbackHTTPServer
from testence.oracle import (
    ExpectedState,
    OracleFailed,
    OracleInconclusive,
    RequestExpectation,
    delete_and_verify_absence,
    save_and_verify_state,
)
from testence.oracle_suggest import net_digest, suggest

BASE = "https://app.test"
PATH = "/api/shops/31/widgets/7"


def reply(status=200, body='{"id":7}', mime="application/json", redirected=False):
    result = Response(status, [("Content-Type", mime)], body)
    result._redirected = redirected
    return result


def deletion(**changes):
    fields = dict(method="DELETE", url=BASE + PATH, status=204, started_ms=1, duration_ms=2)
    return NetRecord(**{**fields, **changes})


def hint(*records, **identity):
    row = net_digest(list(records), bodies=False)
    assert row
    return {"kind": "net", "test": "delete", **row, **identity}


def owner(monkeypatch, replies, *records):
    log = []
    calls = []

    def get(method, url, *, headers, **kwargs):
        calls.append((method, url, headers))
        return replies.pop(0)

    monkeypatch.setattr("testence.api.http_json", get)

    def wait(path, *, predicate, since, **kwargs):
        return next((r for r in log[since:] if r.status and predicate(r)), None)

    engine = SimpleNamespace(
        net_mark=lambda: len(log), network_log=lambda: log, wait_for_response=wait
    )

    def click(*args, **kwargs):
        calls.append("click")
        log.extend(records)

    return SimpleNamespace(
        engine=engine,
        click=Mock(side_effect=click),
        writer=Mock(),
        test_id="case",
        calls=calls,
    )


def remove(actions, **options):
    with ApiClient(BASE) as api:
        args = dict(
            api=api,
            request=RequestExpectation(PATH, "DELETE"),
            read_path=PATH,
            expected=ExpectedState.absent("gone", entity_id=7),
            deadline_ms=0,
            name="widget",
            claim_id="widget.deleted",
            assertion_id="absent",
        )
        return delete_and_verify_absence(actions, object(), **{**args, **options})


@pytest.mark.parametrize(
    "after",
    [
        reply(404, ""),
        reply(404, '{"error":"missing"}'),
        reply(body="null"),
        reply(body="[]"),
        reply(body="{}"),
    ],
)
def test_one_click_between_two_fresh_reads(monkeypatch, after):
    actions = owner(monkeypatch, [reply(), after], deletion())
    assert remove(actions).outcome == "passed"
    first, click, last = actions.calls
    assert click == "click"
    for method, url, headers in (first, last):
        assert (method, url) == ("GET", BASE + PATH)
        assert headers["Cache-Control"] == headers["Pragma"] == "no-cache"
    oracle, assertion = actions.writer.emit.call_args_list
    assert oracle.kwargs["operation"]["present_before"] is True
    assert oracle.kwargs["operation"]["matching_requests"] == 1
    assert assertion.kwargs["outcome"] == "passed" and assertion.kwargs["assertion_id"] == "absent"
    assert assertion.kwargs["claim_id"] == "widget.deleted"


@pytest.mark.parametrize(
    "before",
    [
        reply(404),
        reply(403),
        reply(body="{}"),
        reply(body='{"id":"7"}'),
        reply(body='{"id":7.0}'),
        reply(body='{"id":8}'),
        reply(redirected=True),
    ],
)
def test_wrong_or_missing_item_blocks_click(monkeypatch, before):
    actions = owner(monkeypatch, [before, reply(404)], deletion())
    with pytest.raises(OracleInconclusive, match="before deletion"):
        remove(actions)
    actions.click.assert_not_called()
    assert len(actions.calls) == 1
    assert actions.writer.emit.call_args.kwargs["outcome"] == "inconclusive"


@pytest.mark.parametrize(
    "options",
    [
        {"expected": ExpectedState.absent("gone")},
        {"expected": ExpectedState.absent("gone", entity_id=True)},
        {"expected": ExpectedState.absent("gone", entity_id=8)},
        {"expected": ExpectedState.absent("gone", entity_id=7, stability_ms=1)},
        {"read_path": "/api/shops/32/widgets/7"},
        {"request": RequestExpectation(PATH, "POST")},
        {"request": RequestExpectation(PATH, "DELETE", origin="https://other.test")},
        {"request": RequestExpectation(PATH, "DELETE", predicate=lambda _: True)},
    ],
)
def test_invalid_contract_never_reads_or_clicks(monkeypatch, options):
    actions = owner(monkeypatch, [], deletion())
    with pytest.raises(ValueError):
        remove(actions, **options)
    assert not actions.calls


@pytest.mark.parametrize(
    ("records", "failure"),
    [
        ([], OracleFailed),
        ([deletion(), deletion()], OracleFailed),
        ([deletion(mocked=True)], OracleFailed),
        ([deletion(url=BASE + PATH + "?preview=true")], OracleFailed),
        ([deletion(url="https://other.test" + PATH)], OracleFailed),
        ([deletion(status=200)], OracleFailed),
        ([deletion(response_body="{}")], OracleFailed),
        ([deletion(response_body="<body unavailable>")], OracleFailed),
        ([deletion(status=404)], OracleFailed),
        ([deletion(status=None, failure="aborted")], OracleInconclusive),
    ],
)
def test_no_missing_duplicate_mocked_or_wrong_response_can_pass(monkeypatch, records, failure):
    actions = owner(monkeypatch, [reply(), reply(404)], *records)
    with pytest.raises(failure):
        remove(actions)
    actions.click.assert_called_once()
    assert len(actions.calls) == 2


@pytest.mark.parametrize(
    "after",
    [
        reply(401),
        reply(403),
        reply(404, "<html>login</html>", "text/plain"),
        reply(404, redirected=True),
        reply(body=""),
        reply(body="   "),
        reply(body="not json"),
        reply(body="\vnull\v"),
    ],
)
def test_unusable_read_never_proves_absence(monkeypatch, after):
    actions = owner(monkeypatch, [reply(), after], deletion())
    with pytest.raises(OracleInconclusive):
        remove(actions)
    actions.click.assert_called_once()


def test_normal_save_still_rejects_empty_response(monkeypatch):
    actions = owner(monkeypatch, [], deletion())
    read = Mock()
    with pytest.raises(OracleInconclusive, match="empty or non-JSON"):
        save_and_verify_state(
            actions,
            object(),
            name="delete",
            request=RequestExpectation(PATH, "DELETE"),
            expected=ExpectedState.absent("gone", entity_id=7),
            read=read,
            deadline_ms=0,
        )
    read.assert_not_called()


def test_manual_transitions_are_separate_from_executable_drafts():
    request = deletion(method="POST")
    other = deletion(method="POST", url=BASE + "/api/other")
    both = suggest([hint(request, other, deletion(), deletion(method="POST", status=200))])
    first, second, remove_hint, save_hint = both["candidates"]
    assert first["mutation"] != second["mutation"]
    for row in (first, second):
        assert row["template"] == "manual" and not row["snippet"] and row["strength"] == "weak"
    assert remove_hint["template"] == "delete_and_verify_absence"
    assert save_hint["template"] == "save_and_verify_state"
    assert "expected_fields" in save_hint["snippet"]
    assert any("non-empty JSON" in note for note in save_hint["notes"])


def test_same_shape_is_rendered_once_with_private_attempt_lists(monkeypatch):
    spy = Mock(wraps=oracle_suggest._draft)
    monkeypatch.setattr(oracle_suggest, "_draft", spy)
    rows = [hint(deletion(), proof_id=str(i)) for i in range(10)]
    rows.append(hint(deletion(mocked=True), proof_id="mock"))
    rows.append(hint(deletion(), proof_id="lost", capture_incomplete=True))
    suggestions = suggest(rows)["candidates"]
    spy.assert_called_once()
    assert [c["proof_id"] for c in suggestions] == [str(i) for i in range(10)]
    suggestions[0]["notes"].clear()
    suggestions[0]["fields"].append("local")
    assert suggestions[1]["notes"] and not suggestions[1]["fields"]


def test_response_keys_are_valid_python_even_for_reserved_and_conflicting_names():
    keys = ["class", "a-b", "a_b", "7", "item", "quote", "saved", "created"]
    body = json.dumps(dict.fromkeys(keys, 1))
    row = net_digest(
        [deletion(method="PATCH", status=200, request_body=body, response_body=body)], bodies=True
    )
    (draft,) = suggest([{"kind": "net", **row}])["candidates"]
    ast.parse(draft["snippet"], feature_version=(3, 10))
    for key in keys:
        assert f"expected_fields[{key!r}]" in draft["snippet"]


@pytest.mark.parametrize("lost", [False, True])
def test_pasted_delete_204_checks_browser_and_real_storage(tmp_path, lost):
    _exercise_delete(tmp_path, lost, retained=False)


@pytest.mark.parametrize("lost", [False, True])
def test_pasted_collection_update_checks_browser_and_real_storage(tmp_path, lost):
    _exercise_delete(tmp_path, lost, retained=True)


def _exercise_delete(tmp_path, lost, *, retained):
    calls = []
    collection = PATH.rpartition("/")[0]
    outcome = "Revoked" if retained else "Deleted"

    class Server(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, data=b"", mime="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self.send(
                    200,
                    b"""<button>Delete</button><output>Present</output>
                <script>document.querySelector("button").onclick = async () => {
                  await fetch("/api/shops/31/widgets/7", {method:"DELETE"});
                  document.querySelector("output").textContent="Deleted";
                };</script>""".replace(b"Deleted", outcome.encode()),
                    "text/html",
                )
            elif retained and self.path == collection:
                calls.append("get")
                changed = "delete" in calls
                self.send(
                    200,
                    json.dumps(
                        [
                            {"id": 8, "revoked": changed and lost},
                            {"id": 7, "revoked": changed and not lost},
                        ]
                    ).encode(),
                )
            elif not retained and self.path == PATH:
                calls.append("get")
                if lost or "delete" not in calls:
                    self.send(200, b'{"id":7}')
                else:
                    self.send(404)
            else:
                self.send(404)

        def do_DELETE(self):
            if self.path != PATH:
                self.send(400)
                return
            calls.append("delete")
            self.send(204)

    traffic = [deletion()]
    if retained:
        traffic.append(deletion(method="GET", url=BASE + collection, status=200, started_ms=5))
    (draft,) = suggest([hint(*traffic)])["candidates"]
    ast.parse(draft["snippet"], feature_version=(3, 10))
    with LoopbackHTTPServer(("127.0.0.1", 0), Server) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        writer = EvidenceWriter(tmp_path, worker="")
        engine = PlaywrightCdpEngine(base_url=base, headed=False, debug_port=0)
        try:
            engine.start()
            ex = Actions(engine, writer, "delete")
            ex.goto("/")
            message = Target("css", "output")
            ex.expect_text(message, "Present")
            with ApiClient(base) as api:
                scope = dict(
                    ex=ex,
                    testence_api=api,
                    entity_id=7,
                    parent_id_1=31,
                    DELETE_TARGET=Target("css", "button"),
                    before_fields={"revoked": False},
                    after_fields={"revoked": True},
                )
                # Only this file's synthetic fixture is used to generate code.
                if lost:
                    with pytest.raises(OracleFailed):
                        exec(draft["snippet"], scope)
                else:
                    exec(draft["snippet"], scope)
                ex.expect_text(message, outcome)
            assert calls[:3] == ["get", "delete", "get"] and calls.count("delete") == 1
        finally:
            engine.stop()
            writer.close()
            server.shutdown()
            thread.join()
