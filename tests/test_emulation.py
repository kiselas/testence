"""Device, locale, time zone, geolocation and colour-scheme emulation (L12 item 4).

Settings ``emulation`` becomes options of the browser context Testence creates, so a
suite runs "as a phone in Berlin in dark mode" without a line of Playwright. Each
case reads back what the page itself sees.
"""

from __future__ import annotations

import pytest

from testence.config import Settings
from testence.engine import Target, create_engine
from testence.engine.playwright_cdp import PlaywrightCdpEngine

from .mock_app import MockApp

BERLIN = {"latitude": 52.52, "longitude": 13.405}


@pytest.fixture(scope="module")
def app():
    with MockApp() as mock:
        yield mock.base_url


def _started(emulation: dict, base_url: str) -> PlaywrightCdpEngine:
    engine = PlaywrightCdpEngine(base_url, headed=False, emulation=emulation)
    engine.start()
    return engine


def test_locale_time_zone_and_colour_scheme_reach_the_page(app):
    engine = _started(
        {"locale": "de-DE", "timezone_id": "Europe/Berlin", "color_scheme": "dark"}, app
    )
    try:
        engine.goto("/login")
        assert engine.eval_js("navigator.language") == "de-DE"
        assert engine.eval_js("Intl.DateTimeFormat().resolvedOptions().timeZone") == (
            "Europe/Berlin"
        )
        assert engine.eval_js("matchMedia('(prefers-color-scheme: dark)').matches") is True
        # A fresh context for the next warm test keeps the same emulation.
        engine.reset_session()
        engine.goto("/login")
        assert engine.eval_js("navigator.language") == "de-DE"
    finally:
        engine.stop()


def test_a_named_device_sets_its_viewport_and_user_agent(app):
    engine = _started({"device": "iPhone 13"}, app)
    try:
        # Touch and mobile are asserted as the context options Testence passes, not
        # as navigator.maxTouchPoints: headless Chromium on hosted macOS runners
        # intermittently reports 0 for a context created with has_touch, which is the
        # browser's behaviour, not something the engine decides.
        options = engine._context_options()
        assert (options["has_touch"], options["is_mobile"]) == (True, True)
        engine.goto("/login")
        assert "iPhone" in engine.eval_js("navigator.userAgent")
        # The screen, not the layout: a page without a viewport meta tag lays out at 980.
        assert engine.eval_js("screen.width") == 390
    finally:
        engine.stop()


@pytest.mark.parametrize("masked", [False, True])
def test_screenshot_preserves_density_breakpoint_and_scroll(app, tmp_path, masked):
    from PIL import Image

    engine = PlaywrightCdpEngine(
        app,
        headed=False,
        viewport={"width": 390, "height": 844},
        emulation={"device_scale_factor": 2},
        screenshot_masks=(Target("css", "aside"),) if masked else (),
    )
    state = """() => [devicePixelRatio, innerWidth, innerHeight, scrollY,
                       matchMedia('(min-resolution: 2dppx)').matches,
                       getComputedStyle(document.body).backgroundColor]"""
    expected = [2, 390, 844, 327, True, "rgb(0, 255, 0)"]
    engine.start()
    try:
        page = engine.native_page()
        page.set_content(
            "<style>body{height:4000px;background:red}"
            "@media(min-resolution:2dppx){body{background:lime}}"
            "aside{position:fixed;left:8px;top:8px;width:40px;height:40px;background:blue}"
            "</style><aside></aside>"
        )
        page.evaluate("window.scrollTo(0,327)")
        assert page.evaluate(state) == expected
        path = tmp_path / "scrolled.png"
        engine.screenshot(str(path))
        assert page.evaluate(state) == expected
        with Image.open(path) as png:
            assert png.size == (780, 1688)
            assert png.getpixel((160, 160))[:3] == (0, 255, 0)
            assert png.getpixel((32, 32))[:3] == ((0, 0, 0) if masked else (0, 0, 255))
    finally:
        engine.stop()


def test_fractional_density_overrides_only_device_scale_across_contexts(app):
    engine = _started({"device": "iPhone 13", "device_scale_factor": 1.5}, app)
    try:
        assert engine.eval_js("[devicePixelRatio, screen.width]") == [1.5, 390]
        assert "iPhone" in engine.eval_js("navigator.userAgent")
        engine.reset_session()
        assert engine.eval_js("devicePixelRatio") == 1.5
        sibling = engine.sibling()
        try:
            assert sibling.eval_js("devicePixelRatio") == 1.5
        finally:
            sibling.stop()
    finally:
        engine.stop()


@pytest.mark.parametrize(
    "factor", [True, False, None, "2", 0, -1, 0.49, 4.01, float("nan"), float("inf")]
)
def test_invalid_density_fails_before_launch(factor):
    with pytest.raises(ValueError, match=r"emulation\.device_scale_factor"):
        PlaywrightCdpEngine(emulation={"device_scale_factor": factor})


def test_density_is_explicit_and_recorded():
    assert "device_scale_factor" not in PlaywrightCdpEngine()._context_options()
    for factor in (0.5, 4):
        config = {"device_scale_factor": factor}
        settings = Settings(extra={"emulation": config})
        assert create_engine(settings)._context_options()["device_scale_factor"] == factor
        assert settings.describe()["emulation"] == config
        with pytest.raises(ValueError, match="attached"):
            PlaywrightCdpEngine(cdp_url="http://127.0.0.1:9222", emulation=config)


def test_geolocation_is_granted_with_the_position(app):
    engine = _started({"geolocation": BERLIN}, app)
    try:
        engine.goto("/login")
        position = engine.eval_js(
            "new Promise((ok, fail) => navigator.geolocation.getCurrentPosition("
            "p => ok([p.coords.latitude, p.coords.longitude]), fail))"
        )
        assert position == [52.52, 13.405]
    finally:
        engine.stop()


def test_an_unknown_device_names_the_close_ones(app):
    engine = PlaywrightCdpEngine(app, headed=False, emulation={"device": "iphone 13"})
    with pytest.raises(ValueError, match="did you mean iPhone 13"):
        engine.start()
    engine.stop()


@pytest.mark.parametrize(
    ("emulation", "message"),
    [
        ({"devise": "iPhone 13"}, "unknown emulation field"),
        ({"color_scheme": "sepia"}, "color_scheme"),
        ({"geolocation": {"latitude": 91, "longitude": 0}}, "geolocation"),
        ({"geolocation": {"lat": 1, "lon": 2}}, "geolocation"),
        ({"permissions": "geolocation"}, "permissions"),
        ({"locale": ""}, "locale"),
        ("dark", "must be an object"),
    ],
)
def test_malformed_emulation_is_refused_before_a_browser_starts(emulation, message):
    with pytest.raises(ValueError, match=message):
        PlaywrightCdpEngine(emulation=emulation)


def test_an_attached_browser_is_not_emulated():
    with pytest.raises(ValueError, match="attached"):
        PlaywrightCdpEngine(cdp_url="http://127.0.0.1:9222", emulation={"locale": "de-DE"})


def test_settings_pass_emulation_to_the_engine_and_the_run_fingerprint(tmp_path):
    (tmp_path / "testence.json").write_text(
        '{"extra": {"emulation": {"locale": "fr-FR", "color_scheme": "dark"}}}',
        encoding="utf-8",
    )
    settings = Settings.load(tmp_path)
    engine = create_engine(settings)
    assert engine.emulation == {"locale": "fr-FR", "color_scheme": "dark"}  # type: ignore[attr-defined]
    assert settings.describe()["emulation"] == {"locale": "fr-FR", "color_scheme": "dark"}
