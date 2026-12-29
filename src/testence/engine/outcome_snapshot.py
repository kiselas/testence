"""Collect Playwright visibility and uniqueness in one synchronous selector query."""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from json.encoder import encode_basestring_ascii as quote_selector

from playwright.sync_api import FrameLocator, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine.playwright_wait import (
    ScanArm,
    is_scan_css,
    page_selector,
    plain_page_locators,
    scan_arms,
    scan_css_syntax,
    simple_css_syntax,
)
from testence.engine.protocol import Target

# Every or_ arm runs synchronously in the same isolated selector world.
# Only Playwright decides visibility, including open shadow roots. Each
# matching arm records its index and returns no nodes. The final arm emits
# one detached element. Keep text in a value property, never an attribute:
# Playwright's pw:api preview includes attributes before Testence can redact.
# Fingerprints fill the detached input from the second arm in the same query.
SELECTOR = """(() => {
    let events, count, sample, parentNodeGetter, seen, duplicates;
    // A diagnostic after failure, never an input to a visibility assertion.
    // innerText also returns text for transparent or unrendered elements.
    function preview(root) {
        const check = Element.prototype.checkVisibility;
        if (check) {
            for (let el = root, win = window; ; win = win.parent) {
                if (!check.call(el, {opacityProperty: true, visibilityProperty: true}))
                    return ['hidden', null];
                const box = el.getBoundingClientRect();
                if (box.width <= 0 || box.height <= 0) return ['hidden', null];
                if (win === win.top) {
                    // A descendant can be transparent even when its parent is visible.
                    if (!root.childElementCount && !root.shadowRoot && root.tagName !== 'SLOT')
                        return ['plain', root.innerText ?? null];
                    break;
                }
                el = win.frameElement;
                if (!el) break;  // A cross-origin ancestor cannot be inspected.
            }
        }
        return ['innerText', root.innerText ?? null];
    }
    function queryAll(root, token) {
        if (token === 'sample') {
            sample = root.createElement("input");
            queueMicrotask(() => { sample = undefined; });
            return [sample];
        }
        if (token === 'fingerprint' || token === 'private') {
            sample.value = JSON.stringify((__CURRENT_FINGERPRINT__)(root, token === 'private'));
            return [];
        }
        if (token === 'ancestors' || token.startsWith('above:')) {
            // Only cross a shadow boundary at a real ShadowRoot. Named form
            // controls can shadow parentNode/matches and documents can expose
            // a named element as "host".
            parentNodeGetter ??= Object.getOwnPropertyDescriptor(Node.prototype, 'parentNode').get;
            const container = token === 'ancestors' ? null : token.slice(6);
            let above = container === null;
            const result = [];
            for (let node = root; ;) {
                const next = parentNodeGetter.call(node);
                node = next instanceof ShadowRoot ? next.host : next;
                if (!(node instanceof Element)) break;
                if (above) result.push(node);
                else if (Element.prototype.matches.call(node, container)) above = true;
            }
            return result;
        }
        if (token === 'start' || token === 'preview' || token === 'list') {
            events = [];
            seen = token === 'list' ? 0 : undefined;
            duplicates = 0;
            count = token === 'preview' ? 0 : undefined;
            return [];
        }
        if (!events) throw new Error('incomplete outcome scan');
        if (seen !== undefined) {
            // Remember only occupied and repeated positions, never elements.
            if (/^c[0-8]$/.test(token)) {
                const bit = 1 << Number(token[1]);
                duplicates |= seen & bit;
                seen |= bit;
                return [root];
            }
            if (token === 'end') {
                for (let i = 8; i >= 0; --i)
                    if (duplicates & (1 << i)) events.unshift('d' + i);
            } else {
                const index = token === 'row' ? 0 : /^v[0-7]$/.test(token) ? Number(token[1]) + 1 : -1;
                if (index < 0 || !(seen & (1 << index))) throw new Error('invalid list marker');
            }
        }
        if (token === 'wake') {
            const flags = events.join(",");
            events = undefined;
            if (!flags) return [];
            const result = root.createElement("span");
            result.setAttribute("data-wake", flags);
            return [result];
        }
        if (token === 'end' || token === 'summary') {
            const result = root.createElement(token === 'end' ? "span" : "input");
            if (token === 'end') result.setAttribute("data-scan", events.join(","));
            else result.value = JSON.stringify([count, events]);
            events = undefined;
            return [result];
        }
        if (count === undefined) events.push(token);
        else if (++count <= 3) events.push(preview(root));
        return [];
    }
    return {queryAll, query(root, token) { return queryAll(root, token)[0] || null; }};
})()"""


def supports(target: Target) -> bool:
    """Only combine semantic selectors with no explicit positional selection."""
    # Raw selectors can carry their own frame transitions or selector engines.
    # The same restriction applies to every outer selector in a within chain.
    while True:
        if target.kind == "css" or target.nth is not None:
            return False
        if target.within is None:
            return True
        target = target.within


def supports_outcome(target: Target) -> bool:
    """Keep the original Playwright locator and the common live page or frame."""
    if target.kind != "css":
        return supports(target)
    # No selector engines, chains, positional filters or frame transitions.
    # Unlike a direct JS fingerprint, this query never interprets CSS itself.
    return target.within is None and target.nth is None and simple_css_syntax(target.value)


def _arms(scope: Page | FrameLocator, locators: list[Locator]) -> Locator:
    # Keep both markers on the same live FrameLocator as each arm. Playwright
    # resolves their common frame path strictly, including after replacement.
    arms = []
    for i, locator in enumerate(locators):
        # A second match is ambiguous even if both are hidden. Never
        # deduplicate by node identity: two labels can name the same node.
        arms.append(ScanArm(locator, "second", f"d{i}"))
        arms.append(ScanArm(locator, "visible", f"v{i}"))
    return scan_arms(scope, arms)


@dataclass(slots=True)
class Wake:
    """Keep adverse evidence from one native poll. Never select a winner here."""

    locator: Locator
    flags: str | None = None

    def read(self, timeout_ms: int) -> None:
        self.flags = None
        self.flags = self.locator.get_attribute("data-wake", timeout=timeout_ms)
        if not self.flags:
            raise AssertionError("missing outcome signal")

    def check(self, names: list[str]) -> None:
        visible, duplicate = _decode(self.flags, len(names))
        if duplicate is not None:
            raise AssertionError(f"outcome {names[duplicate]!r} is ambiguous at first observation")
        if len(visible) > 1:
            raise AssertionError(
                f"conflicting outcomes visible at first observation: {[names[i] for i in visible]}"
            )


@dataclass(frozen=True, slots=True)
class Bindings:
    """Keep declarations stable while the DOM under the same scope may change."""

    scope: Page | FrameLocator | None
    bindings: tuple[tuple[str, Target], ...]

    def validate_scope(self, scope: Page | FrameLocator | None) -> None:
        if scope is not self.scope:
            raise AssertionError("outcome scope or declaration changed during observation")

    def validate(self, scope: Page | FrameLocator | None, outcomes: dict[str, Target]) -> None:
        if scope is not self.scope or tuple(outcomes.items()) != self.bindings:
            raise AssertionError("outcome scope or declaration changed during observation")


@dataclass(frozen=True, slots=True)
class Query(Bindings):
    """Live selectors for one wait. No elements, flags or confirmation results."""

    confirmation: Locator
    signal: Locator | None


def prepare(
    scope: Page | FrameLocator,
    outcomes: dict[str, Target],
    locate: Callable[[Target], Locator],
    *,
    signal: bool,
) -> Query:
    bindings = tuple(outcomes.items())
    arms = _arms(scope, [locate(target) for _, target in bindings])
    return Query(
        scope,
        bindings,
        arms.or_(scope.locator("testence_scan=end")),
        arms.or_(scope.locator("testence_scan=wake")) if signal else None,
    )


def snapshot(query: Query, timeout_ms: int, deadline: float | None) -> tuple[list[int], int | None]:
    """Return visible positions and the first ambiguous position in declaration order."""
    if deadline is not None:
        timeout_ms = math.ceil((deadline - time.monotonic()) * 1000)
        if timeout_ms <= 0:
            raise PlaywrightTimeoutError("no time left for outcome scan")
    flags = query.confirmation.get_attribute("data-scan", timeout=timeout_ms)
    return _decode(flags, len(query.bindings))


def _decode(flags: str | None, size: int) -> tuple[list[int], int | None]:
    if flags is None:
        raise AssertionError("missing outcome snapshot")
    if not isinstance(flags, str):
        raise AssertionError("invalid outcome snapshot")
    if not flags:
        return [], None
    # Each arm emits at most one marker, in d0,v0,d1,v1,... order.
    # Check that sparse sequence directly, without formatting two strings
    # for every declared alternative on every wake and confirmation.
    visible: list[int] = []
    duplicate = None
    previous = -1
    for token in flags.split(",", 2 * size):
        digits = token[1:]
        if (
            not digits.isdecimal()
            or not digits.isascii()
            or token[0] not in ("d", "v")
            or (len(digits) > 1 and (digits[0] == "0" or len(digits) > len(str(size))))
        ):
            raise AssertionError("invalid outcome snapshot")
        index = int(digits)
        shown = token[0] == "v"
        position = 2 * index + shown
        if index >= size or position <= previous:
            raise AssertionError("invalid outcome snapshot")
        previous = position
        if shown:
            visible.append(index)
        elif duplicate is None:
            duplicate = index
    return visible, duplicate


def describe(
    scope: Page | FrameLocator, locator: Locator
) -> tuple[int, list[tuple[str, str | None]]]:
    """Read the count and up to three labelled previews in one isolated query."""
    scan = (
        scope.locator("testence_scan=preview")
        .or_(locator.locator("testence_scan=match"))
        .or_(scope.locator("testence_scan=summary"))
    )
    raw = scan.input_value(timeout=500)
    if raw is None:
        raise ValueError("missing match summary")
    count, samples = json.loads(raw)
    if (
        type(count) is not int
        or count < 0
        or not isinstance(samples, list)
        or len(samples) != min(count, 3)
    ):
        raise ValueError("invalid match summary")
    previews = []
    for sample in samples:
        if not isinstance(sample, list) or len(sample) != 2:
            raise ValueError("invalid match preview")
        kind, text = sample
        if kind not in ("plain", "innerText", "hidden") or (
            text is not None and (kind == "hidden" or not isinstance(text, str))
        ):
            raise ValueError("invalid match preview")
        previews.append((kind, text))
    return count, previews


# Match only a complete, unescaped marker and an optional simple descendant field.
# Playwright still evaluates all three selectors, including the text predicate.
_ITEM = r"[.#]?[A-Za-z_][A-Za-z0-9_-]*"
_ROW = rf"(?:{_ITEM} > {_ITEM}:last-child )?{_ITEM}"
_MARKER = rf'{_ITEM}:text-is\("[^"\\\r\n]+"\)'
_LIST = re.compile(rf"({_ROW}):has\(({_MARKER})\)(?: ({_ITEM}))?")
_OWNER = re.compile(rf"({_ROW}):has\((?:({_ITEM}) )?({_MARKER})\)")


def row_parts(css: str) -> tuple[str, str, str | None] | None:
    """Recognize the measured row shape without inspecting the document."""
    match = _LIST.fullmatch(css) if ":has(" in css else None
    return (match[1], match[2], match[3]) if match else None


def _rows(
    scope: Page,
    row: str,
    marker: str,
    container: str | None = None,
    *,
    child: Locator | str | None = None,
) -> Locator:
    # Intersect every marker ancestor with the native row matches. In
    # Playwright 1.62 and_ filters the RIGHT operand. Put the native query
    # last to keep its order for nested rows and open shadow trees.
    # The union of strict ancestors of all matching containers on one
    # path is exactly the strict ancestors of the innermost matching one.
    # Pass only the simple _ITEM captured by _OWNER, never marker text.
    token = "ancestors" if container is None else f"above:{container}"
    # The parsed row and marker are literal CSS parts of an already checked
    # page selector. A Locator child still has to belong to the same frame.
    if plain_page_locators(scope):
        # Playwright uses json.dumps on strings with default ASCII escaping.
        base = f"{marker} >> testence_scan={token} >> internal:and={quote_selector(row)}"
        if child is None:
            return scope.locator(base)
        if isinstance(child, str):
            return scope.locator(f"{base} >> {child} >> internal:and={quote_selector(child)}")
        selector = page_selector(scope, child)
        if type(selector) is str:
            return scope.locator(f"{base} >> internal:chain={quote_selector(selector)}")
    mark = scope.locator(marker)
    rows = scope.locator(row)
    field = scope.locator(child) if isinstance(child, str) else child
    matches = mark.locator(f"testence_scan={token}").and_(rows)
    if isinstance(child, str) and field is not None:
        return matches.locator(child).and_(field)
    return matches.locator(field) if field is not None else matches


def private_field_scope(scope: Page, locator: Locator, target: Target) -> bool:
    """Only reuse an unmodified exact field locator under a single CSS scope."""
    owner = target.within
    if (
        owner is None
        or owner.kind != "css"
        or owner.within is not None
        or owner.nth is not None
        or target.nth is not None
        or not target.matches_exactly()
        or not simple_css_syntax(owner.value)
    ):
        return False
    original = page_selector(scope, locator)
    if original is None:
        return False
    # Compare Playwright's own escaped child selector. Neither construction
    # queries the page. A different scope or custom locator keeps evaluate_all.
    if target.kind == "label" and target.value:
        child = scope.get_by_label(target.value, exact=True)
    elif target.kind == "role" and target.value in ("textbox", "combobox") and target.name:
        child = scope.get_by_role(
            "textbox" if target.value == "textbox" else "combobox", name=target.name, exact=True
        )
    else:
        return False
    field = page_selector(scope, child)
    return bool(field and original == f"{owner.value} >> {field}")


def scoped_row(
    scope: Page, locator: Locator, target: Target, locate: Callable[[Target], Locator]
) -> Locator | None:
    """Build a diagnostic locator only for an unchanged, single-level row scope."""
    owner = target.within
    if (
        owner is None
        or owner.kind != "css"
        or owner.within is not None
        or owner.nth is not None
        or target.nth is not None
        or target.kind not in ("role", "label", "css")
        or ":has(" not in owner.value
        or type(locator) is not Locator
    ):
        return None
    parts = _OWNER.fullmatch(owner.value)
    if not parts or not scan_css_syntax(owner.value):
        return None
    # Check the owner in the actual locator rather than building another
    # Page locator for its prefix. Also reject identical text on other pages.
    original = page_selector(scope, locator)
    if type(original) is not str:
        return None
    # Use Playwright's own escaping and matching modes for the child.
    # Constructing locators does not resolve or read any elements.
    child = locate(replace(target, within=None))
    if target.kind == "css" and not is_scan_css(child, target.value):
        return None
    field = page_selector(scope, child)
    if type(field) is not str or original != f"{owner.value} >> {field}":
        return None
    row, container, marker = parts.groups()
    return _rows(scope, row, marker, container, child=child)


def _fingerprint_scan(scope: Page, locator: Locator, token: str) -> Locator:
    # On the audited binding, first.locator(token) appends these two
    # steps and or_ JSON-encodes the whole arm. Only fold construction
    # on the owning page. Playwright still executes the same selector.
    selector = page_selector(scope, locator)
    if type(selector) is str:
        arm = quote_selector(f"{selector} >> nth=0 >> {token}")
        return scope.locator(f"testence_scan=sample >> internal:or={arm}")
    return scope.locator("testence_scan=sample").or_(locator.first.locator(token))


def fingerprint(
    scope: Page, locator: Locator, css: str | None = None, *, omit_text: bool = False
) -> object:
    """Capture a fresh diagnostic while the native locator is still resolved."""
    parts = row_parts(css) if css else None
    if parts and page_selector(scope, locator) == css:
        row, marker, field = parts
        locator = _rows(scope, row, marker, child=field)
    token = "testence_scan=private" if omit_text else "testence_scan=fingerprint"
    scan = _fingerprint_scan(scope, locator, token)
    raw = scan.input_value(timeout=500)
    return json.loads(raw) if raw else None
