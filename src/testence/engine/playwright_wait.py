"""Version checks for Playwright locator commands and diagnostic snapshots."""

import json
import re
from inspect import signature
from typing import Any, Literal, NamedTuple

from playwright.sync_api import FrameLocator, Locator, Page

from .protocol import Target

try:
    from playwright._repo_version import version as _driver_version
except ImportError:
    _driver_version = ""


_VISIBLE_FILTER = "visible" in signature(Locator.filter).parameters
_MAIN_FRAME = Page.main_frame


def _locator_factories() -> tuple[tuple[type, Any], ...] | None:
    # Only the audited chain forwards a plain CSS string verbatim. Keep
    # private imports optional, including on future Playwright versions.
    if _driver_version != "1.62.0":
        return None
    try:
        from playwright._impl._frame import Frame as ImplFrame
        from playwright._impl._page import Page as ImplPage

        layers = (Page, ImplPage, ImplFrame)
        if any(
            cls.locator.__module__ != cls.__module__
            or cls.locator.__qualname__ != f"{cls.__name__}.locator"
            or hasattr(cls.locator, "__wrapped__")
            for cls in layers
        ):
            return None
        return tuple((cls, cls.locator) for cls in layers)
    except (ImportError, AttributeError):
        return None


_FACTORIES = _locator_factories()


def plain_page_locators(page: Page) -> bool:
    """Only fold intermediate CSS locators on an unchanged native page."""
    if (
        _driver_version != "1.62.0"
        or _FACTORIES is None
        or type(page) is not Page
        or Page.main_frame is not _MAIN_FRAME
    ):
        return False
    impl = getattr(page, "_impl_obj", None)
    frame = getattr(impl, "_main_frame", None)
    for obj, (cls, factory) in zip((page, impl, frame), _FACTORIES, strict=True):
        if (
            type(obj) is not cls
            or getattr(cls, "locator", None) is not factory
            or "locator" in vars(obj)
        ):
            return False
    return True


_TEXT_SELECTOR_META = re.compile(r"""['"\x60\\/>\x00-\x1f\x7f\u2028\u2029\ud800-\udfff]""")
_COMPOUND = r"[.#]?[A-Za-z_][A-Za-z0-9_-]*(?:[.#][A-Za-z_][A-Za-z0-9_-]*)*"
# No whitespace, escapes, selector chains or flags inside the attribute. The
# snapshot script can still split on a single space to find the ancestor.
_ATTRIBUTE = r'\[[A-Za-z_][A-Za-z0-9_-]*="[A-Za-z0-9_./-]+"\]'
_SIMPLE_CSS = re.compile(
    rf"(?:[.#][A-Za-z_][A-Za-z0-9_-]* )?(?:{_COMPOUND}(?:{_ATTRIBUTE})?|{_ATTRIBUTE})"
)
# Diagnostic reads only. One qualified tag or two class/ID ancestors,
# separated by literal descendant spaces. Keep outcome eligibility separate.
_IDENT = r"[A-Za-z_][A-Za-z0-9_-]*"
_DESCENDANT_CSS = re.compile(rf"(?:{_IDENT}[.#]{_IDENT}|[.#]{_IDENT} [.#]{_IDENT}) {_COMPOUND}")


def simple_css_syntax(value: str) -> bool:
    """A native compound with at most one exact attribute and one class or ID ancestor."""
    return _SIMPLE_CSS.fullmatch(value) is not None


def is_field_css(locator: Locator, selector: str, scope: str | None) -> bool:
    """One native compound, optionally under one native compound locator."""
    if _driver_version != "1.62.0" or type(locator) is not Locator:
        return False
    if not re.fullmatch(_COMPOUND, selector):
        return False
    if scope is not None:
        if not re.fullmatch(_COMPOUND, scope):
            return False
        selector = f"{scope} >> {selector}"
    return getattr(getattr(locator, "_impl_obj", None), "_selector", None) == selector


def is_simple_css(locator: Locator, value: str) -> bool:
    """Direct JS reads additionally require the audited, unchanged native locator."""
    return (
        _driver_version == "1.62.0"
        and type(locator) is Locator
        and getattr(getattr(locator, "_impl_obj", None), "_selector", None) == value
        and (simple_css_syntax(value) or _DESCENDANT_CSS.fullmatch(value) is not None)
    )


def scan_css_syntax(value: str) -> bool:
    """Reject explicit selector engines and chains before nesting a CSS query."""
    # Raw engine prefixes can change the selector world. A chain can also
    # switch frames. Leave both on the normal evaluate_all path.
    return (
        ">>" not in value
        and re.match(r"[.#A-Za-z_\[]", value) is not None
        and re.match(r"[A-Za-z_][A-Za-z0-9_:-]*\s*=", value) is None
    )


def is_scan_css(locator: Locator, value: str) -> bool:
    """Only nest an unchanged CSS locator in the isolated diagnostic selector."""
    return (
        _driver_version == "1.62.0"
        and type(locator) is Locator
        and getattr(getattr(locator, "_impl_obj", None), "_selector", None) == value
        and scan_css_syntax(value)
    )


def is_scoped_role(locator: Locator, target: Target) -> bool:
    """Only nest a native role under one unchanged CSS scope in a diagnostic scan."""
    scope = target.within
    if (
        target.kind != "role"
        or target.nth is not None
        or scope is None
        or scope.kind != "css"
        or scope.nth is not None
        or scope.within is not None
        or _driver_version != "1.62.0"
        or type(locator) is not Locator
        or not _SIMPLE_CSS.fullmatch(scope.value)
    ):
        return False
    selector = getattr(getattr(locator, "_impl_obj", None), "_selector", None)
    return (
        isinstance(selector, str)
        and selector.startswith(f"{scope.value} >> internal:role=")
        and selector.count(">>") == 1
    )


def has_fixed_visibility_backoff(locator: Locator) -> bool:
    """This native driver switches to 500 ms polls even on a short wait."""
    return _driver_version == "1.49.0" and type(locator) is Locator


def text_candidate(locator: Locator, text: str, *, exact: bool) -> Locator:
    """Keep Playwright's content filter before strictness and rendered-text checks."""
    if not exact:
        return locator.filter(has_text=text)
    pattern = rf"^\s*{re.escape(text)}\s*$"
    # 1.62 serializes a compiled pattern as its source and JS flags. The
    # default Unicode flag adds no suffix. Avoid compiling each literal in
    # Python only when the selector needs no further quoting or escaping.
    if (
        _driver_version == "1.62.0"
        and type(locator) is Locator
        and type(text) is str
        and text
        and not _TEXT_SELECTOR_META.search(text)
    ):
        return locator.locator(f"internal:has-text=/{pattern}/")
    return locator.filter(has_text=re.compile(pattern))


def visible_only(locator: Locator) -> Locator:
    """Filter the resolved element directly when the installed binding supports it."""
    if _VISIBLE_FILTER and type(locator) is Locator:
        return locator.filter(visible=True)
    return locator.locator(":scope:visible")


def page_selector(page: Page | FrameLocator | None, locator: Locator) -> str | None:
    """Only reuse the full selector with the page that owns its frame."""
    if _driver_version != "1.62.0" or type(locator) is not Locator or type(page) is not Page:
        return None
    impl = getattr(locator, "_impl_obj", None)
    frame = getattr(impl, "_frame", None)
    selector = getattr(impl, "_selector", None)
    if frame is None:
        return None
    # The pinned sync property maps the implementation frame to an API
    # wrapper. Compare the implementation objects directly on this path,
    # without creating a conversion map just to unwrap the same frame.
    if getattr(Page, "main_frame", None) is _MAIN_FRAME:
        owner = page._impl_obj.main_frame
    else:
        owner = getattr(page.main_frame, "_impl_obj", None)
    if frame is not owner:
        return None
    return selector if isinstance(selector, str) and selector else None


class ScanArm(NamedTuple):
    locator: Locator
    position: Literal["second", "first", "visible"]
    marker: str


def scan_arms(scope: Page | FrameLocator, arms: list[ScanArm], *, inline: bool = False) -> Locator:
    """Keep ordered scan markers and native frame checks in one live query."""
    start = "testence_scan=list" if inline else "testence_scan=start"
    # Playwright 1.62 quotes each entire right operand of or_ as JSON.
    # Join once instead of copying every prefix of a growing selector.
    if _VISIBLE_FILTER and type(scope) is Page and _driver_version == "1.62.0":
        parts = [start]
        for locator, position, marker in arms:
            selector = page_selector(scope, locator)
            if type(selector) is not str:
                break
            if position == "visible":
                selector += " >> visible=true"
            index = 1 if position == "second" else 0
            parts.append(json.dumps(f"{selector} >> nth={index} >> testence_scan={marker}"))
        else:
            return scope.locator(" >> internal:or=".join(parts))

    # A single foreign or wrapped locator keeps the entire native chain.
    scan = scope.locator(start)
    for locator, position, marker in arms:
        if position == "visible":
            locator = visible_only(locator)
        candidate = locator.nth(1) if position == "second" else locator.first
        scan = scan.or_(candidate.locator(f"testence_scan={marker}"))
    return scan


def _locator_channel(locator: Locator) -> tuple[str, Any, Any, Any] | None:
    """Choose the audited wire path before dispatch. Never replay a failed request."""
    if _driver_version == "1.62.0" and type(locator) is Locator:
        impl = getattr(locator, "_impl_obj", None)
        selector = getattr(impl, "_selector", None)
        frame = getattr(impl, "_frame", None)
        send = getattr(getattr(frame, "_channel", None), "send", None)
        timeout = getattr(frame, "_timeout", None)
        sync = getattr(locator, "_sync", None)
        if isinstance(selector, str) and callable(send) and callable(timeout) and callable(sync):
            return selector, send, timeout, sync
    return None


def select_value(locator: Locator, value: str) -> list[str]:
    """Send one strict selection. Python 1.62 normally sends valueOrLabel."""
    channel = _locator_channel(locator)
    if channel is None:
        return locator.select_option(value)
    selector, send, timeout, sync = channel
    # Keep the frame's default timeout and Playwright's actionability checks.
    # A label on a different option must never trigger its change handler.
    selected: list[str] = sync(
        send(
            "selectOption",
            timeout,
            {"selector": selector, "strict": True, "options": [{"value": value}]},
        )
    )
    return selected


def wait_text_candidate(locator: Locator, timeout_ms: int) -> None:
    """Match the JS locator's waitForSelector request without returning an unused node."""
    # The Python 1.62 binding drops the handle, but the connection holds it
    # until page close. Restrict this private wire option to the tested build.
    channel = _locator_channel(locator)
    if channel is None:
        locator.wait_for(state="visible", timeout=timeout_ms)
        return
    selector, send, timeout, sync = channel
    sync(
        send(
            "waitForSelector",
            timeout,
            {
                "selector": selector,
                "strict": True,
                "state": "visible",
                "timeout": timeout_ms,
                "omitReturnValue": True,
            },
        )
    )


def is_default_test_id(locator: Locator, value: str) -> bool:
    """Only specialize an exact, unescaped data-testid on the audited driver."""
    if _driver_version != "1.62.0" or type(locator) is not Locator:
        return False
    selector = getattr(getattr(locator, "_impl_obj", None), "_selector", None)
    return selector == f'internal:testid=[data-testid="{value}"s]'
