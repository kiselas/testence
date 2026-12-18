"""Collect Playwright visibility and uniqueness in one synchronous selector query."""

from __future__ import annotations

import math
import time

from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.engine.playwright_wait import visible_only

# Every or_ arm runs synchronously in the same isolated selector world.
# Only Playwright decides visibility, including open shadow roots. Each
# matching arm records its index and returns no nodes. The final arm emits
# one detached element so get_attribute reads the completed result without
# re-reading the page. No page nodes or results survive a completed query.
SELECTOR = """(() => {
    let events;
    function queryAll(root, token) {
        if (token === 'start') {
            events = [];
            return [];
        }
        if (!events) throw new Error('incomplete outcome scan');
        if (token === 'end') {
            const result = root.createElement("span");
            result.setAttribute("data-scan", events.join(","));
            events = undefined;
            return [result];
        }
        events.push(token);
        return [];
    }
    return {queryAll, query(root, token) { return queryAll(root, token)[0] || null; }};
})()"""


def snapshot(
    page: Page, locators: list[Locator], timeout_ms: int, deadline: float | None
) -> tuple[list[int], int | None]:
    """Return visible positions and the first ambiguous position in declaration order."""
    scan = page.locator("testence_scan=start")
    for i, locator in enumerate(locators):
        # A second match is ambiguous even if both are hidden. Never
        # deduplicate by node identity: two labels can name the same node.
        scan = scan.or_(locator.nth(1).locator(f"testence_scan=d{i}"))
        scan = scan.or_(visible_only(locator).first.locator(f"testence_scan=v{i}"))
    scan = scan.or_(page.locator("testence_scan=end"))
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
