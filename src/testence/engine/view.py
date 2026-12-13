"""A declarative, simultaneous observation of a reactive DOM in its current frame."""

from __future__ import annotations

from typing import Any

from .conditions import validate_wait

_PROPERTIES = {"text", "value", "texts", "texts_any_order", "count", "attributes"}


def validate_view(checks: list[dict[str, Any]], timeout_ms: int) -> None:
    """Reject ambiguous selectors, vacuous views and malformed checks before opening a page."""
    validate_wait(timeout_ms=timeout_ms)
    if not isinstance(checks, list) or not 1 <= len(checks) <= 16:
        raise ValueError("checks requires 1 to 16 conditions")
    positive = False
    for index, check in enumerate(checks):
        label = f"checks[{index}]"
        if not isinstance(check, dict) or len(check) != 2:
            raise ValueError(f"{label} needs one selector and one condition")
        selectors = check.keys() & {"css", "testid"}
        properties = check.keys() & _PROPERTIES
        if len(selectors) != 1 or len(properties) != 1:
            raise ValueError(f"{label} needs css or testid and one supported condition")
        selector = check[selectors.pop()]
        if not isinstance(selector, str) or not selector.strip() or "\0" in selector:
            raise ValueError(f"{label} needs a non-empty selector")
        key = properties.pop()
        value = check[key]
        if key == "count":
            if type(value) is not int or not 0 <= value <= 2**53 - 1:
                raise ValueError(f"{label} needs a non-negative integer count")
            positive |= value > 0
            continue
        if key in ("text", "value"):
            valid = isinstance(value, str)
        elif key == "attributes":
            valid = (
                isinstance(value, dict)
                and bool(value)
                and all(
                    isinstance(k, str) and k.strip() and isinstance(v, str)
                    for k, v in value.items()
                )
            )
        else:
            valid = (
                isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)
            )
        if not valid:
            raise ValueError(f"invalid {key} in {label}")
        positive = True
    if not positive:
        raise ValueError("a view needs a positive condition alongside absence")


# Re-resolve every selector on every sample. Do not retain elements across a remount.
# The same synchronous evaluation must see the entire view. Values travel as data.
VIEW_JS = r"""({checks, testIdAttribute}) => {
    const visible = el => {
        const visibility = getComputedStyle(el).visibility;
        if (visibility !== 'visible') return false;
        const rect = el.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
    };
    const text = el => (el.innerText ?? el.textContent ?? '').trim();
    return checks.every(check => {
        const selector = check.css ?? ('[' + CSS.escape(testIdAttribute) + '="' +
                                       CSS.escape(check.testid) + '"]');
        const nodes = Array.from(document.querySelectorAll(selector));
        if ('count' in check) return nodes.length === check.count;
        if ('texts' in check || 'texts_any_order' in check) {
            const expected = check.texts ?? check.texts_any_order;
            if (nodes.length !== expected.length || !nodes.every(visible)) return false;
            const actual = nodes.map(text);
            const ordered = 'texts' in check;
            if (!ordered) actual.sort();
            const wanted = ordered ? expected : [...expected].sort();
            return actual.every((s, i) => s === wanted[i]);
        }
        if (nodes.length !== 1 || !visible(nodes[0])) return false;
        const el = nodes[0];
        if ('text' in check) return text(el) === check.text;
        if ('value' in check) return el.matches('input,textarea,select') && el.value === check.value;
        return Object.entries(check.attributes).every(([k, v]) => el.getAttribute(k) === v);
    });
}"""
