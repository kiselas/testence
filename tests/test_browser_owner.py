"""An isolated reuse owner is a browser factory, with no test state of its own."""

from unittest.mock import Mock

import pytest

from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.pytest_plugin import _start_browser_owner


@pytest.mark.parametrize("scope", ["attached", "persistent", "sibling"])
def test_worker_start_rejects_nonowners_before_opening_a_driver(scope, monkeypatch):
    engine = PlaywrightCdpEngine(
        cdp_url="http://127.0.0.1:1" if scope == "attached" else None,
        user_data_dir="unused" if scope == "persistent" else None,
    )
    engine._shares_driver = scope == "sibling"
    launch = Mock()
    monkeypatch.setattr(engine, "_open_session", launch)
    with pytest.raises(RuntimeError, match="isolated"):
        _start_browser_owner(engine)
    launch.assert_not_called()


def test_owner_does_not_bypass_a_custom_start():
    class Custom(PlaywrightCdpEngine):
        def start(self):
            self.started = True

    owner = Custom()
    _start_browser_owner(owner)
    assert owner.started


def test_partial_worker_start_still_releases_owned_resources(monkeypatch):
    owner = PlaywrightCdpEngine()
    driver = Mock(spec_set=["stop"])
    browser = Mock(spec_set=["close"])

    def fail(*, browser_only):
        assert browser_only
        owner._pw = driver
        owner._browser = browser
        owner._launched_here = True
        raise RuntimeError("interrupted startup")

    monkeypatch.setattr(owner, "_open_session", fail)
    with pytest.raises(RuntimeError, match="interrupted startup"):
        _start_browser_owner(owner)
    driver.stop.assert_called_once_with()
    browser.close.assert_called_once_with()
    assert owner._browser is owner._pw is owner._context is None


def test_failed_first_context_does_not_poison_owner_or_next_test(monkeypatch):
    owner = PlaywrightCdpEngine(headed=False, trace="on", video="retain-on-failure")
    _start_browser_owner(owner)
    try:
        assert owner._browser.contexts == []
        assert owner._context is owner._page is owner._video_dir is None
        assert not owner._tracing and not owner._owns_context

        def fail(engine):
            assert engine._shares_driver and engine._context is not None
            raise RuntimeError("failed setup")

        with monkeypatch.context() as patch:
            patch.setattr(PlaywrightCdpEngine, "_configure_context", fail)
            with pytest.raises(RuntimeError, match="failed setup"):
                owner.sibling()
        assert owner._browser.contexts == []
        first = owner.sibling()
        try:
            assert first._browser is owner._browser and first._pw is owner._pw
            assert owner._browser.contexts == [first._context]
            assert first._context.pages == [first._page]
            assert first._video_dir.is_dir() and first._tracing
            assert owner._video_dir is None and not owner._tracing
            first._page.set_content("<button>Ready</button>")
            assert first._page.get_by_role("button", name="Ready").is_visible()
        finally:
            first.stop()
        assert owner._browser.contexts == []
    finally:
        owner.stop()
    assert owner._browser is owner._pw is None
    owner.start()
    try:
        assert owner._browser.contexts == [owner._context]
        assert owner._context.pages == [owner._page]
        assert owner._tracing and owner._video_dir.is_dir()
    finally:
        owner.stop()
