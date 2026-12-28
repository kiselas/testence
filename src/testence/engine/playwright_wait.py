"""Version checks for Playwright text waits and diagnostic snapshots."""

import re
from inspect import signature

from playwright.sync_api import Locator

from .protocol import Target

try:
    from playwright._repo_version import version as _driver_version
except ImportError:
    _driver_version = ""


_VISIBLE_FILTER = "visible" in signature(Locator.filter).parameters
_COMPOUND = r"[.#]?[A-Za-z_][A-Za-z0-9_-]*(?:[.#][A-Za-z_][A-Za-z0-9_-]*)*"
# No whitespace, escapes, selector chains or flags inside the attribute. The
# snapshot script can still split on a single space to find the ancestor.
_ATTRIBUTE = r'\[[A-Za-z_][A-Za-z0-9_-]*="[A-Za-z0-9_./-]+"\]'
_SIMPLE_CSS = re.compile(
    rf"(?:[.#][A-Za-z_][A-Za-z0-9_-]* )?(?:{_COMPOUND}(?:{_ATTRIBUTE})?|{_ATTRIBUTE})"
)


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
    """A native compound with at most one exact attribute and one class or ID ancestor."""
    return (
        _driver_version == "1.62.0"
        and type(locator) is Locator
        and getattr(getattr(locator, "_impl_obj", None), "_selector", None) == value
        and _SIMPLE_CSS.fullmatch(value) is not None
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


def is_scan_css(locator: Locator, value: str) -> bool:
    """Only nest an unchanged CSS locator in the isolated diagnostic selector."""
    # Raw engine prefixes can change the selector world. A chain can also
    # switch frames. Leave both on the normal evaluate_all path.
    return (
        _driver_version == "1.62.0"
        and type(locator) is Locator
        and getattr(getattr(locator, "_impl_obj", None), "_selector", None) == value
        and ">>" not in value
        and re.match(r"[.#A-Za-z_\[]", value) is not None
        and re.match(r"[A-Za-z_][A-Za-z0-9_:-]*\s*=", value) is None
    )


def has_fixed_visibility_backoff(locator: Locator) -> bool:
    """This native driver switches to 500 ms polls even on a short wait."""
    return _driver_version == "1.49.0" and type(locator) is Locator


def visible_only(locator: Locator) -> Locator:
    """Filter the resolved element directly when the installed binding supports it."""
    if _VISIBLE_FILTER and type(locator) is Locator:
        return locator.filter(visible=True)
    return locator.locator(":scope:visible")


def wait_text_candidate(locator: Locator, timeout_ms: int) -> None:
    """Match the JS locator's waitForSelector request without returning an unused node."""
    # The Python 1.62 binding drops the handle, but the connection holds it
    # until page close. Restrict this private wire option to the tested build.
    # Choose the path *before* dispatch. Never replay a failed request.
    if _driver_version == "1.62.0" and type(locator) is Locator:
        impl = getattr(locator, "_impl_obj", None)
        selector = getattr(impl, "_selector", None)
        frame = getattr(impl, "_frame", None)
        send = getattr(getattr(frame, "_channel", None), "send", None)
        timeout = getattr(frame, "_timeout", None)
        sync = getattr(locator, "_sync", None)
        if isinstance(selector, str) and callable(send) and callable(timeout) and callable(sync):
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
            return
    locator.wait_for(state="visible", timeout=timeout_ms)


def is_default_test_id(locator: Locator, value: str) -> bool:
    """Only specialize an exact, unescaped data-testid on the audited driver."""
    if _driver_version != "1.62.0" or type(locator) is not Locator:
        return False
    selector = getattr(getattr(locator, "_impl_obj", None), "_selector", None)
    return selector == f'internal:testid=[data-testid="{value}"s]'
