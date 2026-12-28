"""An optimized fingerprint must stay on the original page and resolve fresh rows."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from playwright.sync_api import Error, Locator, Page

from testence.engine import Target, outcome_snapshot, playwright_wait
from testence.engine.playwright_cdp import PlaywrightCdpEngine

MARKER = 'span:text-is("Item 1")'
OWNER = f".row:has(.source {MARKER})"
DIRECT = f".row:has({MARKER}) button"
BUTTON = Target("role", "button", name="Save", within=Target("css", OWNER))


@pytest.mark.parametrize("reason", ["own", "other", "missing", "unknown version", "empty"])
def test_frame_identity_is_required_before_using_the_selector(monkeypatch, reason):
    monkeypatch.setattr(
        playwright_wait, "_driver_version", "other" if reason == "unknown version" else "1.62.0"
    )
    page = object.__new__(Page)
    frame = object()
    page._impl_obj = SimpleNamespace(main_frame=frame)
    loc = object.__new__(Locator)
    loc._impl_obj = SimpleNamespace(
        _frame=None if reason == "missing" else object() if reason == "other" else frame,
        _selector="" if reason == "empty" else DIRECT,
    )
    assert playwright_wait.page_selector(page, loc) == (DIRECT if reason == "own" else None)


def test_overridden_page_property_preserves_the_public_frame_check(monkeypatch):
    monkeypatch.setattr(playwright_wait, "_driver_version", "1.62.0")
    page = object.__new__(Page)
    frame = object()
    page._impl_obj = SimpleNamespace(main_frame=frame)
    monkeypatch.setattr(Page, "main_frame", SimpleNamespace(_impl_obj=object()))
    loc = object.__new__(Locator)
    loc._impl_obj = SimpleNamespace(_frame=frame, _selector=DIRECT)
    assert playwright_wait.page_selector(page, loc) is None


@pytest.mark.parametrize("child", [None, "button", "locator"])
def test_wrapped_scope_preserves_native_intersections(child):
    page = Mock()
    mark, rows, field = Mock(), Mock(), Mock()
    page.locator.side_effect = [mark, rows, field]
    inner = field if child == "locator" else child
    actual = outcome_snapshot._rows(page, ".row", MARKER, ".source", child=inner)
    mark.locator.assert_called_once_with("testence_scan=above:.source")
    parent = mark.locator.return_value
    parent.and_.assert_called_once_with(rows)
    matches = parent.and_.return_value
    if child is None:
        assert actual is matches
    elif child == "button":
        matches.locator.assert_called_once_with("button")
        matches.locator.return_value.and_.assert_called_once_with(field)
        assert actual is matches.locator.return_value.and_.return_value
    else:
        matches.locator.assert_called_once_with(field)
        assert actual is matches.locator.return_value


@pytest.fixture(scope="module")
def browser():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=3000)
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()


@pytest.mark.parametrize("container", [None, ".source"])
@pytest.mark.parametrize(
    "child,name",
    [
        (None, None),
        ("button", None),
        ("role", "Save"),
        ("role", 'A "name"'),
        ("role", "x >> nth=1"),
        ("role", "🍲"),
        ("role", r"a\b"),
    ],
)
def test_live_row_selector_preserves_native_composition(browser, container, child, name):
    page = browser.native_page()
    token = "ancestors" if container is None else f"above:{container}"
    native = page.locator(MARKER).locator(f"testence_scan={token}").and_(page.locator(".row"))
    inner = page.get_by_role("button", name=name, exact=True) if child == "role" else child
    if child == "button":
        native = native.locator("button").and_(page.locator("button"))
    elif child == "role":
        native = native.locator(inner)
    result = outcome_snapshot._rows(page, ".row", MARKER, container, child=inner)
    assert result._impl_obj._frame is native._impl_obj._frame
    assert result._impl_obj._selector == native._impl_obj._selector


@pytest.mark.parametrize("source", ["other page", "other child", "different target", "wrong owner"])
def test_foreign_or_modified_selector_cannot_be_rebuilt_on_this_page(browser, source):
    page = browser.native_page()
    other = page.context.new_page() if source in ("other page", "other child") else page
    try:
        scope = other if source == "other page" else page
        owner = ".another" if source == "wrong owner" else OWNER
        name = "Other" if source == "different target" else "Save"
        native = scope.locator(owner).get_by_role("button", name=name, exact=True)
        child_page = other if source == "other child" else page
        child = child_page.get_by_role("button", name="Save", exact=True)
        assert outcome_snapshot.scoped_row(page, native, BUTTON, lambda _: child) is None
        if source == "other page":
            with pytest.raises(Error, match="same frame"):
                outcome_snapshot.fingerprint(page, other.locator(DIRECT), DIRECT)
    finally:
        if other is not page:
            other.close()


@pytest.mark.parametrize("private", [False, True])
def test_direct_row_reads_current_first_match_after_replacement(browser, private):
    page = browser.native_page()
    page.set_content("""<div class="row"><span>Item 1</span><button id="a">First</button>
        <button id="b">Second</button></div><button id="outside">Outside</button>""")
    locator = page.locator(DIRECT)
    script = browser._PRIVATE_FIRST_FINGERPRINT if private else browser._FIRST_FINGERPRINT
    for key in ("a", "new", "b", None):
        result = outcome_snapshot.fingerprint(page, locator, DIRECT, omit_text=private)
        assert result == locator.evaluate_all(script)
        if key is None:
            assert result is None
            break
        assert isinstance(result, dict) and result["id"] == key
        if private:
            assert result["text"] == ""
        if key == "a":
            locator.first.evaluate("""node => node.outerHTML = '<button id="new">New</button>'""")
        else:
            locator.first.evaluate("node => node.remove()")
