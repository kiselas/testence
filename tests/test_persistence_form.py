"""The static browser preflight and each synthetic Save navigation have separate receipts."""

import hashlib
import json
import runpy
from unittest.mock import Mock

import pytest

from bench import loopback_integrity
from bench import persistence_proof as proof


@pytest.mark.parametrize("channel", [None, "chromium-headless-shell"])
@pytest.mark.parametrize("exit_code", [1, 2])
def test_bad_preflight_stops_before_creating_save_run(tmp_path, monkeypatch, channel, exit_code):
    preflight = Mock(return_value=exit_code)
    monkeypatch.setattr(loopback_integrity, "check", preflight)
    out = tmp_path / "stopped"
    with pytest.raises(SystemExit) as failure:
        proof.run(out, proof.VALID, channel=channel, check_integrity=True)
    assert failure.value.code == exit_code
    preflight.assert_called_once_with(channel or "chromium")
    assert not out.exists()


def test_checked_save_digests_are_bound_to_variants(tmp_path):
    proof.install_form_checks(tmp_path, list(proof.OUTCOMES))
    digests = json.loads((tmp_path / "forms.json").read_bytes())
    assert set(digests) == set(proof.OUTCOMES)
    for variant, digest in digests.items():
        html = proof.form_html(variant)
        assert hashlib.sha256(html.encode()).hexdigest() == digest
        if variant == "shortcut":
            assert "Saved" in html and "fetch" not in html
        else:
            assert "Pending" in html
            write = "neighbour" if variant.startswith("other-write") else variant
            assert html.count(f'fetch("/api/save/{write}"') == (2 if variant == "twice" else 1)
    assert digests["helper"] != digests["reference"]
    assert digests["other-write"] == digests["other-write-existing"]


@pytest.mark.parametrize("fault", ["absent", "swapped", "alias", "missing", "extra", "modified"])
def test_worker_checks_the_requested_variant_and_original_response(tmp_path, monkeypatch, fault):
    from playwright.sync_api import Page

    proof.install_form_checks(tmp_path, list(proof.OUTCOMES))
    monkeypatch.syspath_prepend(str(tmp_path))
    fixture = runpy.run_path(str(tmp_path / "conftest.py"))["checked_form"]
    ex = Mock()
    ex.engine.base_url = "http://127.0.0.1:1234"
    method = Mock()
    monkeypatch.setattr(Page, "goto", method)
    variant = "other-write" if fault == "alias" else "reference"
    page = Mock(url=ex.engine.base_url + "/form/" + variant)
    response = method.return_value
    response.url = page.url
    response.status = 200
    response.frame = page.main_frame
    response.from_service_worker = False
    response.request.method = "GET"
    response.request.redirected_from = None
    response.request.is_navigation_request.return_value = True
    html = proof.form_html(variant)
    if fault == "alias":
        page.url = response.url = ex.engine.base_url + "/form/other-write-existing"
    if fault == "swapped":
        page.url = response.url = ex.engine.base_url + "/form/helper"
        html = proof.form_html("helper")
    if fault == "modified":
        html = html.replace("<output ", "<output\t")
    response.body.return_value = html.encode()
    if fault == "absent":
        with pytest.raises(KeyError):
            next(fixture.__wrapped__(ex, "unknown"))
        method.assert_not_called()
        return
    check = fixture.__wrapped__(ex, variant)
    next(check)
    calls = {"missing": 0, "extra": 2}.get(fault, 1)
    for _ in range(calls):
        Page.goto(page, page.url)
    reason = {
        "swapped": "navigation",
        "alias": "navigation",
        "modified": "changed",
        "extra": "multiple",
        "missing": "missing",
    }[fault]
    with pytest.raises(pytest.fail.Exception, match=reason):
        next(check)
    assert method.call_count == calls
    assert response.body.call_count == int(fault == "modified")
    assert ex.note.call_args.kwargs["form_integrity"] == reason
    assert Page.goto is method


def test_save_matrix_cannot_silently_drop_assertions(tmp_path):
    import subprocess
    import sys

    out = tmp_path / "disabled"
    completed = subprocess.run(
        [sys.executable, "-O", "-B", proof.__file__, "--out", str(out), "--check-integrity"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode != 0 and not out.exists()
    assert "Enable assertions" in completed.stderr
