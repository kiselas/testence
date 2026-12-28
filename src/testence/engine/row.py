"""Sample rendered text and button states atomically, inside a single live scope."""

from __future__ import annotations

import math
import time
from typing import Any

from playwright.sync_api import FrameLocator, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from testence.together import counted_list

from .playwright_wait import ScanArm, is_scan_css, scan_arms, text_candidate
from .protocol import RowCheck, SplitRow, Target
from .rendered_text import rendered_text


def _count_in_place(
    scope: Page | FrameLocator,
    row: Locator,
    children: dict[Target, Locator],
    checks: list[RowCheck],
) -> bool:
    # Counting relies on Playwright visiting each unfiltered result exactly once
    # before the next selector part. Limit this to the tested driver and grammar.
    if (
        not any(c.method == "expect_count" for c in checks)
        or type(scope) is not Page
        or not 2 <= len(checks) <= 8
        or not is_scan_css(row, "html")
        or list(children) != [c.target for c in checks]
        or not all(is_scan_css(loc, t.value) for t, loc in children.items())
    ):
        return False
    try:
        return counted_list([dict(target=c.target.describe(), check=c.method) for c in checks])
    except ValueError:
        return False


def build_scan(
    scope: Page | FrameLocator,
    row: Locator,
    children: dict[Target, Locator],
    checks: list[RowCheck],
) -> Locator:
    # Each arm runs in the isolated Playwright selector world. Only the end arm
    # returns a detached result. Count second matches before applying filters.
    # A document can have a zero-height html box with visible fixed headings.
    # Only the headings need a visible box. Keep the row check for scoped fields.
    headings = bool(checks) and all(
        c.target.within is None
        and c.target.kind == "role"
        and c.target.value == "heading"
        and c.method == "expect_text"
        for c in checks
    )
    inline = _count_in_place(scope, row, children, checks)
    arms: list[ScanArm] = []
    if inline:
        row = row.locator("testence_scan=c0")
    else:
        arms.extend(
            ScanArm(element, "second", f"d{i}")
            for i, element in enumerate((row, *children.values()))
        )
    arms.append(ScanArm(row, "first" if headings else "visible", "row"))
    buttons = {c.target for c in checks if c.method in ("expect_enabled", "expect_disabled")}
    for i, check in enumerate(checks):
        candidate = children[check.target]
        if inline:
            candidate = candidate.locator(f"testence_scan=c{i + 1}")
        if check.method == "expect_text":
            if not check.expected:
                raise ValueError("missing exact row text")
            text = check.expected
            candidate = text_candidate(candidate, text, exact=True).locator(
                rendered_text(text, True)
            )
            if check.target in buttons:
                candidate = candidate.and_(scope.get_by_role("button", name=text, exact=True))
        elif check.method in ("expect_enabled", "expect_disabled"):
            candidate = candidate.and_(
                scope.get_by_role("button", disabled=check.method == "expect_disabled")
            )
        elif check.method != "expect_count" or check.expected != "1":
            raise ValueError("unsupported row check")
        arms.append(ScanArm(candidate, "visible", f"v{i}"))
    scan = scan_arms(scope, arms, inline=inline)
    return scan.or_(scope.locator("testence_scan=end"))


def decode(flags: str | None, positions: list[int]) -> list[str | None]:
    if flags is None:
        raise RuntimeError("missing simultaneous observation")
    if type(flags) is not str:
        raise RuntimeError("invalid simultaneous observation")
    tokens = flags.split(",") if flags else []
    found = set(tokens)
    allowed = (
        [f"d{i}" for i in range(max(positions) + 1)]
        + ["row"]
        + [f"v{i}" for i in range(len(positions))]
    )
    if tokens != [tag for tag in allowed if tag in found]:
        raise RuntimeError("invalid simultaneous observation")
    return [
        "ambiguous"
        if "d0" in found or f"d{pos}" in found
        else "mismatch"
        if "row" not in found or f"v{i}" not in found
        else None
        for i, pos in enumerate(positions)
    ]


def _poll_gap(misses: int) -> int:
    # Short remounts benefit from a few close samples. Bound the number
    # so a permanently wrong row does not keep polling at high frequency.
    return 12 if misses <= 6 else 40


def sample(
    page: Page,
    scan: Locator,
    positions: list[int],
    deadline: float,
    *,
    counted: bool = False,
    count_index: int | None = None,
    record: dict[str, Any] | None = None,
) -> list[str | None]:
    last = None
    previous = None
    samples = changes = seen = 0
    misses = timeouts = late = 0
    reading = paused = 0.0
    started = time.monotonic()
    while (left := deadline - started) > 0:
        try:
            flags = scan.get_attribute("data-scan", timeout=math.ceil(left * 1000))
        except PlaywrightTimeoutError:
            reading += time.monotonic() - started
            timeouts = 1
            break
        received = time.monotonic()
        reading += received - started
        if received > deadline:
            late = 1
            break
        # Every poll reads the complete live selector. Only skip parsing an
        # identical, already validated string in this invocation. A match
        # always ends the loop, so this cannot reuse a successful result.
        samples += 1
        if last is None or type(flags) is not str or flags != previous:
            last = decode(flags, positions)
            changes += int(previous is not None)
            previous = flags
            # A count can still change while the outgoing screen is mounted.
            if not any(last) or (not counted and "ambiguous" in last):
                break
            # Diagnostic only. Never return the union of separate observations.
            if (
                record is not None
                and "ambiguous" not in last
                and (not counted or (count_index is not None and last[count_index] is None))
            ):
                for i, reason in enumerate(last):
                    if reason is None:
                        seen |= 1 << i
        pause_start = time.monotonic()
        remaining = (deadline - pause_start) * 1000
        if remaining <= 0:
            break
        # Leave a final opportunity to observe a replacement near the deadline.
        misses += 1
        page.wait_for_timeout(min(_poll_gap(misses), remaining / 2 if remaining > 8 else remaining))
        started = time.monotonic()
        paused += started - pause_start
    if last is None:
        raise TimeoutError("no complete row sample within the shared deadline")
    if record is not None:
        split = any(last) and "ambiguous" not in last and seen == (1 << len(last)) - 1
        record["row_samples"] = (samples, changes, int(split))
        # Only the engine ledger supplies an enclosing duration for these costs.
        if record.get("op") == "observe_together":
            record["row_cost"] = (misses, timeouts, late, round(reading * 1e6), round(paused * 1e6))
        if split:
            return SplitRow(last)
    return last
