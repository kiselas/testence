"""Collect Playwright visibility and uniqueness in one synchronous selector query."""

from __future__ import annotations

import json
import math
import re
import time

from playwright.sync_api import FrameLocator, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine.playwright_wait import visible_only
from testence.engine.protocol import Target

# Every or_ arm runs synchronously in the same isolated selector world.
# Only Playwright decides visibility, including open shadow roots. Return
# diagnostics on detached elements, never touching the page. Row snapshots
# need no accumulator. Other scans reset theirs at the start of each query.
SELECTOR = """(() => {
    const fingerprint = __CURRENT_FINGERPRINT__;
    let events, count, seen, duplicates;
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
        if (token === 'ancestors') {
            const result = [];
            for (let p = root; (p = p.parentElement || p.getRootNode().host);) result.push(p);
            return result;
        }
        if (token === 'capture' || token === 'missing') {
            const result = document.createElement("span");
            if (token === 'capture')
                result.setAttribute("data-scan", JSON.stringify(fingerprint(root)));
            return [result];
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
        if (token === 'end' || token === 'summary') {
            const result = root.createElement("span");
            const data = count === undefined ? events.join(",") : JSON.stringify([count, events]);
            result.setAttribute("data-scan", data);
            events = undefined;
            return [result];
        }
        if (token === 'fingerprint') {
            events.push(JSON.stringify(fingerprint(root)));
            return [];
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


def snapshot(
    scope: Page | FrameLocator, locators: list[Locator], timeout_ms: int, deadline: float | None
) -> tuple[list[int], int | None]:
    """Return visible positions and the first ambiguous position in declaration order."""
    # Keep both markers on the same live FrameLocator as each arm. Playwright
    # resolves their common frame path strictly, including after replacement.
    scan = scope.locator("testence_scan=start")
    for i, locator in enumerate(locators):
        # A second match is ambiguous even if both are hidden. Never
        # deduplicate by node identity: two labels can name the same node.
        scan = scan.or_(locator.nth(1).locator(f"testence_scan=d{i}"))
        scan = scan.or_(visible_only(locator).first.locator(f"testence_scan=v{i}"))
    scan = scan.or_(scope.locator("testence_scan=end"))
    if deadline is not None:
        timeout_ms = math.ceil((deadline - time.monotonic()) * 1000)
        if timeout_ms <= 0:
            raise PlaywrightTimeoutError("no time left for outcome scan")
    flags = scan.get_attribute("data-scan", timeout=timeout_ms)
    if flags is None:
        raise AssertionError("missing outcome snapshot")
    entries = flags.split(",") if flags else []
    visible = []
    duplicate = None
    expected = []
    markers = set(entries)
    for i in range(len(locators)):
        if f"d{i}" in markers:
            expected.append(f"d{i}")
            if duplicate is None:
                duplicate = i
        if f"v{i}" in markers:
            expected.append(f"v{i}")
            visible.append(i)
    if entries != expected:
        raise AssertionError("invalid outcome snapshot")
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
    raw = scan.get_attribute("data-scan", timeout=500)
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
_LIST = re.compile(
    rf"((?:{_ITEM} > {_ITEM}:last-child )?{_ITEM})"
    rf':has\(({_ITEM}:text-is\("[^"\\\r\n]+"\))\)(?: ({_ITEM}))?'
)


def row_parts(css: str) -> tuple[str, str, str | None] | None:
    """Recognize the measured row shape without inspecting the document."""
    match = _LIST.fullmatch(css) if ":has(" in css else None
    return (match[1], match[2], match[3]) if match else None


def fingerprint(scope: Page, locator: Locator, css: str | None = None) -> object:
    """Capture a fresh diagnostic while the native locator is still resolved."""
    parts = row_parts(css) if css else None
    if parts:
        # Instead of querying every subtree for the same text, intersect
        # marker ancestors with the native row matches. Test all ancestors,
        # not just the nearest row. In Playwright 1.62, and_ filters the
        # RIGHT operand. Put each native query last to preserve its order
        # even for nested rows or markers in an open shadow tree.
        row, marker, field = parts
        parents = scope.locator(marker).locator("testence_scan=ancestors")
        rows = parents.and_(scope.locator(row))
        locator = rows.locator(field).and_(scope.locator(field)) if field else rows
        # In 1.62 or_ visits distinct detached roots in operand order.
        # Project only the first match, then supply an empty sentinel so
        # absence completes immediately without a separate start/end scan.
        scan = (
            locator.first.locator("testence_scan=capture")
            .or_(scope.locator("testence_scan=missing"))
            .first
        )
    else:
        scan = (
            scope.locator("testence_scan=start")
            .or_(locator.first.locator("testence_scan=fingerprint"))
            .or_(scope.locator("testence_scan=end"))
        )
    raw = scan.get_attribute("data-scan", timeout=500)
    return json.loads(raw) if raw else None
