"""An HTTP check on the actual navigation must not issue another GET or trust its length."""

import hashlib
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from bench.session_form import form_status
from bench.session_scale import FORM, verify_form_checks

URL = "http://127.0.0.1:1234/form"
DIGEST = hashlib.sha256(FORM.encode()).hexdigest()


def capture():
    page = Mock(url=URL)
    response = Mock(url=URL, status=200, frame=page.main_frame, from_service_worker=False)
    response.request.method = "GET"
    response.request.redirected_from = None
    response.request.is_navigation_request.return_value = True
    response.body.return_value = FORM.encode()
    return page, response


def test_existing_response_only():
    page, response = capture()
    assert form_status([(page, response)], URL, DIGEST) == "ok"
    response.body.assert_called_once_with()
    page.goto.assert_not_called()
    page.request.get.assert_not_called()


@pytest.mark.parametrize("fault", ["changed", "missing", "none", "multiple", "read-error"])
def test_missing_or_changed_document_never_passes(fault):
    page, response = capture()
    seen = [(page, response)]
    if fault == "changed":
        body = FORM.replace("\n ", "\n\t", 1).encode()
        assert len(body) == len(FORM.encode()) and body != FORM.encode()
        response.body.return_value = body
        assert form_status(seen, URL, DIGEST) == "changed"
    elif fault == "missing":
        assert form_status([], URL, DIGEST) == "missing"
    elif fault == "none":
        assert form_status([(page, None)], URL, DIGEST) == "missing"
    elif fault == "multiple":
        assert form_status(seen * 2, URL, DIGEST) == "multiple"
    else:
        response.body.side_effect = RuntimeError("private-marker")
        assert form_status(seen, URL, DIGEST) == "unreadable"
    assert response.body.call_count == int(fault in ("changed", "read-error"))


@pytest.mark.parametrize(
    "fault",
    ["status", "address", "redirect", "document", "frame", "method", "navigation", "worker"],
)
def test_reject_bad_navigation_before_accessing_body(fault):
    page, response = capture()
    if fault == "status":
        response.status = 404
    elif fault == "address":
        response.url = URL + "?other"
    elif fault == "redirect":
        response.request.redirected_from = Mock()
    elif fault == "document":
        page.url = URL + "?new"
    elif fault == "frame":
        response.frame = Mock()
    elif fault == "method":
        response.request.method = "POST"
    elif fault == "navigation":
        response.request.is_navigation_request.return_value = False
    elif fault == "worker":
        response.from_service_worker = True
    assert form_status([(page, response)], URL, DIGEST) == "navigation"
    response.body.assert_not_called()


def test_controller_requires_exactly_one_success_per_attempt():
    tests = [SimpleNamespace(proof_id=f"p{i}", variant_id=f"v{i}") for i in range(2)]
    a, b = [dict(kind="note", form_integrity="ok", form_check_us=0, **vars(t)) for t in tests]
    verify_form_checks(SimpleNamespace(tests=tests, events=[b, a]), 2)
    for events in (
        [a],
        [a, a],
        [a, b, b],
        [a, dict(b, proof_id="p0")],
        [a, dict(b, variant_id="v0")],
        [a, dict(b, form_integrity="changed")],
        [a, dict(b, form_check_us=True)],
        [a, dict(b, form_check_us=-1)],
        [a, dict(b, kind="assertion")],
    ):
        with pytest.raises(RuntimeError, match="integrity evidence"):
            verify_form_checks(SimpleNamespace(tests=tests, events=events), 2)
