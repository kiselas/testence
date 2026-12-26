"""What every kit shares: reading the page in one evaluation, waiting on a predicate.

Kits drive the page only through ``ex``: a ``Target`` for a DSL step, or a recorded
``ex.step`` around an engine-protocol call (``eval_js``, ``wait_for_predicate_js``).
No kit imports the browser library, sleeps, or retries an interaction.
"""

from __future__ import annotations

import json
from typing import Any

from testence.engine import Capability, Target, require_capabilities


def call(function: str, *args: Any) -> str:
    """A JavaScript expression that applies ``function`` to JSON-encoded ``args``.

    The engine evaluates an expression, not a function with arguments, so the
    arguments travel as literals. JSON is a subset of JavaScript literal syntax, and
    escaping ``<`` keeps a value from ever closing a script context.
    """
    encoded = ", ".join(json.dumps(arg, ensure_ascii=False).replace("<", "\\u003c") for arg in args)
    return f"({function})({encoded})"


def read(ex: Any, intent: str, function: str, *args: Any, target: Target | None = None) -> Any:
    """Evaluate ``function(*args)`` once, as one recorded step, and return its value."""
    with ex.step(intent, target):
        require_capabilities(ex.engine, "kit read", Capability.JAVASCRIPT)
        return ex.engine.eval_js(call(function, *args))


def wait_until(
    ex: Any,
    intent: str,
    predicate: str,
    *args: Any,
    describe: str | None = None,
    target: Target | None = None,
    timeout_ms: int | None = None,
) -> None:
    """Wait for ``predicate(*args)`` to hold, as one recorded check.

    Playwright requires a timely confirmation. Older engines report timeout
    and read errors alike, so their False is settled by a direct evaluation.
    The diagnostic description never supplies a successful verdict.
    """
    with ex.step(intent, target, check=True):
        require_capabilities(ex.engine, "kit wait", Capability.JAVASCRIPT)
        expression = call(predicate, *args)
        strict = callable(getattr(type(ex.engine), "wait_for_kit_predicate", None))
        if strict:
            held = ex.engine.wait_for_kit_predicate(expression, timeout_ms)
            if type(held) is not bool:
                raise RuntimeError("invalid kit observation")
        else:
            held = ex.engine.wait_for_predicate_js(expression, timeout_ms) or ex.engine.eval_js(
                expression
            )
        if held:
            return
        seen = ex.engine.eval_js(call(describe, *args)) if describe else None
        detail = f"; the page showed {json.dumps(seen, ensure_ascii=False)}" if describe else ""
        reason = "no timely confirmation" if strict else "the condition never held"
        raise AssertionError(f"{intent}: {reason}{detail}")


_DOCUMENT = "() => String(performance.timeOrigin)"


def stays_false(
    ex: Any,
    intent: str,
    predicate: str,
    *args: Any,
    within_ms: int,
    describe: str | None = None,
    target: Target | None = None,
) -> None:
    """Check that ``predicate(*args)`` stays false for ``within_ms``, as one check.

    Playwright confirms the observation interval in the same document.
    Older engines use document checks and a final direct evaluation.
    The window must be at least 1 ms (0 would fall back to the step budget).
    """
    if type(within_ms) is not int or within_ms < 1:
        raise ValueError("within_ms must be a positive integer number of milliseconds")
    with ex.step(intent, target, check=True):
        require_capabilities(ex.engine, "kit wait", Capability.JAVASCRIPT)
        expression = call(predicate, *args)
        if callable(getattr(type(ex.engine), "wait_for_kit_predicate", None)):
            held = ex.engine.wait_for_kit_predicate(expression, within_ms, negative=True)
            if type(held) is not bool:
                raise RuntimeError("invalid kit observation")
        else:
            document = ex.engine.eval_js(_DOCUMENT)
            held = ex.engine.wait_for_predicate_js(expression, within_ms)
            if ex.engine.eval_js(_DOCUMENT) != document:
                raise RuntimeError(
                    f"{intent}: the page navigated during the check; it proves nothing"
                )
            held = held or ex.engine.eval_js(expression)
        if held:
            seen = ex.engine.eval_js(call(describe, *args)) if describe else None
            detail = f": {json.dumps(seen, ensure_ascii=False)}" if describe else ""
            raise AssertionError(f"{intent}: the condition held{detail}")


def xpath_literal(text: str) -> str:
    """``text`` as an XPath 1.0 string literal, whatever quotes it contains."""
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    parts = text.split('"')
    return "concat(" + ", '\"', ".join(f'"{part}"' for part in parts) + ")"


def css_string(text: str) -> str:
    """``text`` as a double-quoted CSS string."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def choose_controlled_option(ex: Any, trigger: Target, label: str, option: str) -> None:
    """Open once. Resolve the controlled list globally because it may live in a portal."""
    ex.click(trigger, intent=f"open the options of {label!r}")
    ids = (ex.attribute(trigger, "aria-controls") or "").split()
    if len(ids) != 1:
        raise AssertionError(f"field {label!r} must control exactly one listbox")
    selector = f"[id={css_string(ids[0])}]"
    ex.expect_count(Target("css", selector), 1, intent=f"one controlled popup for {label!r}")
    popup = Target("css", f'[role="listbox"]{selector}')
    ex.click(
        Target("role", "option", name=option, exact=True, within=popup),
        intent=f"choose {option!r} in {label!r}",
    )


__all__ = [
    "call",
    "choose_controlled_option",
    "css_string",
    "read",
    "stays_false",
    "wait_until",
    "xpath_literal",
]
