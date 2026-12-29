"""Folding the diagnostic locator must preserve the native selector and read."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error, Locator, Page

from testence.engine import Target, outcome_snapshot, playwright_wait
from testence.engine._fingerprint import FingerprintFailure
from testence.engine.playwright_cdp import PlaywrightCdpEngine


@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("value", ['a"b', "Кнопка 🍲", "a >> nth=1", "line\nbreak", r"a\b"])
def test_one_native_locator_encodes_the_entire_arm(monkeypatch, private, value):
    import json

    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    frame = object()
    page = object.__new__(Page)
    monkeypatch.setattr(Page, "main_frame", SimpleNamespace(_impl_obj=frame))
    build = Mock()
    monkeypatch.setattr(Page, "locator", build)
    loc = object.__new__(Locator)
    loc._impl_obj = SimpleNamespace(_frame=frame, _selector=value)
    token = "testence_scan=private" if private else "testence_scan=fingerprint"
    scan = outcome_snapshot._fingerprint_scan(page, loc, token)
    assert scan is build.return_value
    build.assert_called_once_with(
        "testence_scan=sample >> internal:or=" + json.dumps(value + " >> nth=0 >> " + token)
    )


@pytest.mark.parametrize("version", ["", "1.61.0", "1.62.1", "1.62.0"])
def test_wrapped_locators_keep_native_composition(monkeypatch, version):
    monkeypatch.setattr(playwright_wait, "_driver_version", version)
    page, loc = Mock(), Mock()
    token = "testence_scan=private"
    scan = outcome_snapshot._fingerprint_scan(page, loc, token)
    page.locator.assert_called_once_with("testence_scan=sample")
    loc.first.locator.assert_called_once_with(token)
    page.locator.return_value.or_.assert_called_once_with(loc.first.locator.return_value)
    assert scan is page.locator.return_value.or_.return_value


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("private", [True, False])
@pytest.mark.parametrize("name", ["ОК", 'A "name"', r"X\Y", "x >> nth=1", "🍲"])
def test_native_equivalence_and_replacement(browser, private, name):
    page = browser.native_page()
    page.set_content("<section><button id=a>First</button><button id=b>Second</button></section>")
    page.locator("button").evaluate_all(
        "(nodes, name) => nodes.forEach(n => n.setAttribute('aria-label', name))", name
    )
    loc = page.locator("section").get_by_role("button", name=name, exact=True)
    token = "testence_scan=private" if private else "testence_scan=fingerprint"
    native = page.locator("testence_scan=sample").or_(loc.first.locator(token))
    scan = outcome_snapshot._fingerprint_scan(page, loc, token)
    assert scan._impl_obj._selector == native._impl_obj._selector
    script = browser._PRIVATE_FIRST_FINGERPRINT if private else browser._FIRST_FINGERPRINT
    for key in ("a", "b", None):
        expected = loc.evaluate_all(script)
        actual = outcome_snapshot.fingerprint(page, loc, omit_text=private)
        assert actual == expected
        if key is None:
            assert actual is None
        else:
            assert isinstance(actual, dict)
            assert actual["id"] == key
            assert actual["text"] == ("" if private else {"a": "First", "b": "Second"}[key])
            loc.first.evaluate("el => el.remove()")


def test_foreign_page_preserves_the_frame_error(browser):
    page = browser.native_page()
    other = page.context.new_page()
    try:
        with pytest.raises(Error, match="same frame"):
            outcome_snapshot.fingerprint(page, other.locator("button"))
    finally:
        other.close()


@pytest.mark.parametrize("version", ["", "1.61.0", "1.62.1"])
def test_other_versions_use_native_or(browser, monkeypatch, version):
    page = browser.native_page()
    loc = page.locator("button")
    monkeypatch.setattr(playwright_wait, "_driver_version", version)
    compose = Mock(side_effect=RuntimeError("native composition"))
    monkeypatch.setattr(Locator, "or_", compose)
    with pytest.raises(RuntimeError, match="native composition"):
        outcome_snapshot.fingerprint(page, loc)
    compose.assert_called_once()


@pytest.mark.parametrize("reply", [RuntimeError("failed read"), "{", "[]"])
def test_failed_read_is_not_replayed_or_recorded_as_absence(browser, monkeypatch, reply):
    read = Mock(side_effect=[reply])
    monkeypatch.setattr(Locator, "input_value", read)
    fallback = Mock(side_effect=AssertionError("unexpected fallback"))
    monkeypatch.setattr(Locator, "evaluate_all", fallback)
    result = browser.element_fingerprint(Target("role", "button", name="Save"))
    assert isinstance(result, FingerprintFailure)
    read.assert_called_once_with(timeout=500)
    fallback.assert_not_called()
