"""Network waits retain live records and bind a response to the action that sent it."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from testence.dsl.steps import Actions, StepFailed
from testence.engine import NetRecord, NetworkCaptureError, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.oracle import (
    ExpectedState,
    OracleInconclusive,
    RequestExpectation,
    save_and_verify,
    save_and_verify_state,
)

PATH = "/api/widgets"
URL = "https://app.test" + PATH


def post(**changes):
    return replace(NetRecord("POST", URL, 201, 1, 2), **changes)


def engine():
    instance = PlaywrightCdpEngine()
    instance._page = Mock(
        spec_set=["wait_for_timeout"], wait_for_timeout=Mock(side_effect=AssertionError)
    )
    return instance


@pytest.mark.parametrize("wait", ["wait_for_request", "wait_for_response"])
@pytest.mark.parametrize("mark", [True, False, -1, 2, 0.0, None])
def test_bad_marks_cannot_skip_a_request_or_capture_loss(wait, mark):
    instance = engine()
    instance._net.append(post())
    instance._last_network_drop = 1
    with pytest.raises(ValueError, match="network capture position"):
        getattr(instance, wait)(PATH, since=mark)
    instance._page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize("wait", ["wait_for_request", "wait_for_response"])
@pytest.mark.parametrize("fragment", ["", " ", "POST", "pAtCh", "GET", "TRACE", " /widgets"])
def test_bad_fragments_fail_before_browser_access(wait, fragment):
    with pytest.raises(ValueError, match="URL"):
        getattr(PlaywrightCdpEngine(), wait)(fragment)


@pytest.mark.parametrize("outcome", ["body", "aborted", "second", "both", "new", "gap"])
def test_interleaved_noise_is_filtered_once_but_pending_records_stay_live(outcome):
    instance = engine()
    checked = []

    class Address(str):
        def __contains__(self, value):
            checked.append(value)
            return super().__contains__(value)

    first = post(status=None)
    second = post(status=None)
    third = post(response_body='{"id":"ok"}')
    noise = [post(url=Address("https://app.test/other")) for _ in range(500)]
    noise += [post(url=Address(URL), method="GET") for _ in range(500)]
    instance._net.extend([post(), first, *noise, second])
    visited = []
    polls = []

    def eligible(record):
        visited.append(id(record))
        return record.failure is not None or record.response_body == third.response_body

    def advance(ms):
        polls.append(ms)
        if len(polls) == 1:
            instance._net.append(post(url=Address("https://app.test/later")))
            return
        assert len(polls) == 2
        if outcome in {"body", "both"}:
            first.status, first.response_body = 200, third.response_body
        if outcome in {"second", "both"}:
            second.status, second.response_body = 200, third.response_body
        if outcome == "aborted":
            first.failure = "aborted"
        if outcome == "new":
            instance._net.append(third)
        if outcome == "gap":
            instance._last_network_drop = len(instance._net)

    instance._page.wait_for_timeout = advance

    def wait():
        return instance.wait_for_response(PATH, method="post", since=1, predicate=eligible)

    if outcome == "gap":
        with pytest.raises(NetworkCaptureError):
            wait()
    else:
        expected = {"aborted": None, "second": second, "new": third}.get(outcome, first)
        assert wait() is expected
    assert polls == [10, 10]
    assert checked == [PATH] * 1001
    final = [first] if outcome in {"body", "both"} else [first, second]
    if outcome == "new":
        final.append(third)
    assert visited == list(map(id, [first, second] * 2 + final))
    (timing,) = instance.wait_ledger()
    assert timing["ok"] is (outcome not in {"gap", "aborted"})


def test_predicate_cost_exhausts_the_same_deadline(monkeypatch):
    instance = engine()
    instance._net.append(post())
    now = [1.0]
    monkeypatch.setattr(playwright_cdp, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def reject(record):
        now[0] += 0.006
        return False

    def advance(ms):
        assert ms == pytest.approx(4)
        now[0] += ms / 1000

    instance._page.wait_for_timeout = Mock(side_effect=advance)
    assert instance.wait_for_response(PATH, predicate=reject, timeout_ms=10) is None
    instance._page.wait_for_timeout.assert_called_once()
    (timing,) = instance.wait_ledger()
    assert timing["ms"] == 16 and timing["ok"] is False


@pytest.mark.parametrize(
    "fragment, method, timeout",
    [
        ("POST", None, 100),
        ("", "GET", 100),
        (None, "GET", 100),
        (PATH, "", 100),
        (PATH, "POST ", 100),
        (PATH, "PO ST", 100),
        (PATH, None, False),
        (PATH, None, 0),
        (PATH, None, -10),
        (PATH, None, 1.5),
        (RequestExpectation(PATH, "POST"), "PATCH", 100),
    ],
)
def test_invalid_filters_never_enter_the_action(fragment, method, timeout):
    instance = engine()
    instance.net_mark = Mock(side_effect=AssertionError)
    with pytest.raises(ValueError):
        with Actions(instance, Mock(), "case").expect_request(
            fragment, method=method, timeout_ms=timeout
        ):
            pytest.fail("invalid filters allowed the action")
    instance.net_mark.assert_not_called()


@pytest.mark.parametrize("verb", ["GET", "head", "OPTIONS", "Trace"])
def test_read_only_methods_cannot_be_mutation_expectations(verb):
    with pytest.raises(ValueError, match="mutation"):
        RequestExpectation(PATH, verb)


@pytest.mark.parametrize("mark", [None, -1, True])
@pytest.mark.parametrize("api", ["legacy", "state", "block"])
def test_invalid_adapter_mark_prevents_the_click(monkeypatch, mark, api):
    instance = engine()
    instance.capture_network_bodies = api == "state"
    instance.net_mark = Mock(return_value=mark)
    owner = Actions(instance, Mock(), "case")
    click = Mock(side_effect=AssertionError)
    monkeypatch.setattr(owner, "click", click)
    view = Mock(side_effect=AssertionError)
    with pytest.raises(
        StepFailed if api == "block" else OracleInconclusive, match="network capture position"
    ):
        if api == "block":
            with owner.expect_request(PATH):
                click()
        elif api == "legacy":
            save_and_verify(
                owner, object(), name="save", expect_request=PATH, ui_view=view, api_view=view
            )
        else:
            save_and_verify_state(
                owner,
                object(),
                name="save",
                request=RequestExpectation(PATH, "POST"),
                expected=ExpectedState.fields("stored", {"saved": True}, entity_id=7),
                read=view,
                assertion_id="a.saved",
                claim_id="c.saved",
            )
    click.assert_not_called()
    view.assert_not_called()


@pytest.mark.parametrize("legacy", [True, False])
def test_bad_oracle_arguments_are_rejected_before_save(legacy):
    owner = SimpleNamespace(engine=engine(), writer=Mock(), test_id="case", click=Mock())
    read = Mock(side_effect=AssertionError)
    with pytest.raises(ValueError, match="URL|timeout_ms"):
        if legacy:
            save_and_verify(
                owner, object(), name="save", expect_request="POST", ui_view=read, api_view=read
            )
        else:
            save_and_verify_state(
                owner,
                object(),
                name="save",
                request=RequestExpectation(PATH, "POST"),
                expected=ExpectedState.fields("stored", {"saved": True}, entity_id=7),
                read=read,
                request_timeout_ms=0,
                assertion_id="a.saved",
                claim_id="c.saved",
            )
    owner.click.assert_not_called()
    read.assert_not_called()


@pytest.mark.parametrize(
    "defect",
    [
        "stale",
        "copy",
        "gap",
        "wrong_url",
        "wrong_method",
        "pending",
        "aborted",
        "bool",
        "zero",
        "fake",
    ],
)
def test_block_never_publishes_invalid_responses(defect):
    instance = engine()
    old = post(status=None)
    instance._net.append(old)
    current = post()
    wrong = {
        "wrong_url": post(url="https://app.test/other"),
        "wrong_method": post(method="GET"),
        "pending": post(status=None),
        "aborted": post(failure="aborted"),
        "bool": post(status=True),
        "zero": post(status=0),
    }
    entry = wrong.get(defect, current)
    result = {"stale": old, "copy": replace(current), "fake": False}.get(defect, entry)
    instance.wait_for_response = Mock(return_value=result)
    action = Mock()
    with pytest.raises(StepFailed, match="NetworkCaptureError"):
        with Actions(instance, Mock(), "case").expect_request(PATH, method="POST") as sent:
            action()
            old.status = 201
            instance._net.append(entry)
            if defect == "gap":
                instance._last_network_drop = 2
    assert sent.record is None
    action.assert_called_once()
    instance.wait_for_response.assert_called_once_with(
        PATH, method="POST", since=1, timeout_ms=3000, predicate=None
    )


@pytest.mark.parametrize("defect", ["ignored", "other", "changed"])
def test_adapter_must_return_the_record_accepted_by_the_structured_filter(defect):
    instance = engine()
    instance.capture_network_bodies = True
    accepted = post(request_body='{"operationName":"Save"}')
    other = post(request_body='{"operationName":"Preview"}')

    def wrong(*args, predicate, **kwargs):
        if defect == "ignored":
            return other
        assert predicate(accepted)
        if defect == "other":
            return other
        accepted.request_body = other.request_body
        return accepted

    instance.wait_for_response = wrong
    expected = RequestExpectation(PATH, "POST", graphql_operation="Save")
    with pytest.raises(StepFailed, match="unmatched response"):
        with Actions(instance, Mock(), "case").expect_request(expected) as sent:
            instance._net.extend([accepted, other])
    assert sent.record is None


@pytest.mark.parametrize("mocked,status", [(True, 201), (False, 409), (False, 201)])
def test_accepted_response_preserves_identity_without_a_second_predicate_call(mocked, status):
    instance = engine()
    matches = Mock(return_value=True)
    expected = RequestExpectation(PATH, "POST", predicate=matches)
    current = post(mocked=mocked, status=status)
    instance._net.append(replace(current))
    with Actions(instance, Mock(), "case").expect_request(expected, method="post") as sent:
        instance._net.append(current)
    assert sent.response is current
    matches.assert_called_once_with(current)
    instance._page.wait_for_timeout.assert_not_called()


@pytest.mark.parametrize(
    "defect", ["missing", "stale", "copied", "duplicate", "aborted", "read_only"]
)
def test_legacy_save_cannot_pass_on_matching_old_views_or_background_reads(defect):
    instance = engine()
    old, current = post(), post()
    instance._net.append(old)
    instance.wait_for_request = Mock(side_effect=AssertionError)
    instance.wait_for_response = Mock(
        return_value={"stale": old, "copied": replace(current), "duplicate": current}.get(defect)
    )
    instance.wait_for_predicate_js = Mock(side_effect=AssertionError)

    def click(*args, **kwargs):
        if defect == "read_only":
            instance._net.append(post(method="GET", status=200))
        if defect in {"copied", "duplicate", "stale"}:
            instance._net.append(current)
        if defect == "duplicate":
            instance._net.append(post())
        if defect == "aborted":
            instance._net.append(post(status=None, failure="aborted"))

    owner = SimpleNamespace(
        engine=instance, writer=Mock(), test_id="case", click=Mock(side_effect=click)
    )
    view = Mock(return_value={"name": "unchanged"})
    with pytest.raises(
        AssertionError, match="no write|outside the marked|multiple matching|no completed response"
    ):
        save_and_verify(
            owner, object(), name="widget", expect_request=PATH, ui_view=view, api_view=view
        )
    owner.click.assert_called_once()
    instance.wait_for_response.assert_called_once()
    instance.wait_for_request.assert_not_called()
    view.assert_not_called()


@pytest.mark.parametrize("method", ["GET", "OPTIONS", "HEAD"])
def test_legacy_save_waits_past_a_read_to_observe_the_write(method):
    instance = engine()
    instance.wait_for_predicate_js = Mock(return_value=True)
    instance._net.append(post())
    write = post(status=None)
    owner = SimpleNamespace(
        engine=instance,
        writer=Mock(),
        test_id="case",
        click=Mock(
            side_effect=lambda *a, **kw: instance._net.extend(
                [post(method=method, status=200), write]
            )
        ),
    )
    instance._page.wait_for_timeout = Mock(side_effect=lambda delay: setattr(write, "status", 201))
    observed = []

    def ui():
        observed.append(("ui", write.status))
        return {"name": "new"}

    def api():
        observed.append(("api", write.status))
        return {"name": "new"}

    assert (
        save_and_verify(
            owner, object(), name="widget", expect_request=PATH, ui_view=ui, api_view=api
        )
        == []
    )
    assert observed == [("ui", 201), ("api", 201)]
    instance._page.wait_for_timeout.assert_called_once_with(10)
    owner.click.assert_called_once()
    instance.wait_for_predicate_js.assert_called_once()
