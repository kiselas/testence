"""Collect Playwright visibility and uniqueness in one synchronous selector query."""

from __future__ import annotations

import json
import math
import time

from playwright.sync_api import FrameLocator, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine.playwright_wait import visible_only
from testence.engine.protocol import Target

# Every or_ arm runs synchronously in the same isolated selector world.
# Only Playwright decides visibility, including open shadow roots. Each
# matching arm records its index and returns no nodes. The final arm emits
# one detached element so get_attribute reads the completed result without
# re-reading the page. No page nodes or results survive a completed query.
SELECTOR = """(() => {
    let events, count;
    function queryAll(root, token) {
        if (token === 'start' || token === 'preview') {
            events = [];
            count = token === 'preview' ? 0 : undefined;
            return [];
        }
        if (!events) throw new Error('incomplete outcome scan');
        if (token === 'end' || token === 'summary') {
            const result = root.createElement("span");
            const data = count === undefined ? events.join(",") : JSON.stringify([count, events]);
            result.setAttribute("data-scan", data);
            events = undefined;
            return [result];
        }
        if (token === 'fingerprint') {
            events.push(JSON.stringify((__CURRENT_FINGERPRINT__)(root)));
            return [];
        }
        if (count === undefined) events.push(token);
        else if (++count <= 3) events.push(root.innerText ?? null);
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


def describe(scope: Page | FrameLocator, locator: Locator) -> tuple[int, list[str | None]]:
    """Read the count and up to three inner texts in the same isolated query."""
    scan = (
        scope.locator("testence_scan=preview")
        .or_(locator.locator("testence_scan=match"))
        .or_(scope.locator("testence_scan=summary"))
    )
    raw = scan.get_attribute("data-scan", timeout=500)
    if raw is None:
        raise ValueError("missing match summary")
    count, texts = json.loads(raw)
    if (
        type(count) is not int
        or count < 0
        or not isinstance(texts, list)
        or len(texts) != min(count, 3)
        or any(t is not None and not isinstance(t, str) for t in texts)
    ):
        raise ValueError("invalid match summary")
    return count, texts


def fingerprint(scope: Page, locator: Locator) -> object:
    """Capture a fresh diagnostic while the native locator is still resolved."""
    scan = (
        scope.locator("testence_scan=start")
        .or_(locator.first.locator("testence_scan=fingerprint"))
        .or_(scope.locator("testence_scan=end"))
    )
    raw = scan.get_attribute("data-scan", timeout=500)
    return json.loads(raw) if raw else None
