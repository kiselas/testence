"""One isolated selector query per sample, no row contents in its reply."""

from __future__ import annotations

import json
import math
import re
import time
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import FrameLocator, Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .row import _poll_gap

# As in outcome_snapshot, all arms run synchronously in the isolated
# Playwright world. Match the table before filtering visibility, including
# duplicate or hidden tables. No web application code receives the plan.
SELECTOR = r"""(() => {
    function visible(el) {
        const rect = el.getBoundingClientRect();
        return el.isConnected && rect.width > 0 && rect.height > 0 &&
            el.checkVisibility({opacityProperty:true,visibilityProperty:true});
    }
    function painted(cell) {
        if (!visible(cell)) return false;
        const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
        const range = document.createRange();
        for (let node; (node = walker.nextNode());) {
            if (!node.data.trim()) continue;
            if (node.parentElement !== cell && !visible(node.parentElement)) return false;
            range.selectNodeContents(node);
            if (!Array.from(range.getClientRects()).some(r => r.width > 0 && r.height > 0))
                return false;
        }
        return true;
    }
    function sample(table, columns, rows) {
        if (!(table instanceof HTMLTableElement)) return 'unsupported';
        if (!visible(table)) return 'hidden';
        for (let win = window; win !== win.top; win = win.parent) {
            const frame = win.frameElement;
            if (!frame) return 'unavailable';
            if (!visible(frame)) return 'hidden';
        }
        const wanted = new Map();
        for (const row of rows) {
            const key = JSON.stringify(row);
            wanted.set(key, (wanted.get(key) || 0) + 1);
        }
        let count = 0, matched = 0, repeats = 0;
        for (const row of table.rows) {
            if (row.parentElement === table.tHead || row.parentElement === table.tFoot) continue;
            if (!visible(row)) return 'hidden';
            const cells = row.cells;
            for (const cell of cells)
                if (cell.colSpan !== 1 || cell.rowSpan !== 1) return 'span';
            const values = [];
            for (const index of columns) {
                const cell = cells[index - 1];
                if (!cell) return 'column';
                if (cell.querySelector('table')) return 'nested';
                if (!painted(cell)) return 'hidden';
                values.push(cell.innerText.trim());
            }
            count++;
            const key = JSON.stringify(values);
            const left = wanted.get(key);
            if (left) {
                wanted.set(key, left - 1);
                matched++;
            } else if (left === 0) repeats++;
        }
        if (matched === rows.length && count === matched) {
            const fingerprint = (__FINGERPRINT__)(table, true);
            fingerprint.text = '';
            return JSON.stringify(fingerprint);
        }
        return 'missing=' + (rows.length - matched) +
            ' unexpected=' + (count - matched) + ' duplicates=' + repeats;
    }
    let status;
    function queryAll(root, token) {
        if (token === 'start') {
            status = 'missing';
            return [];
        }
        if (!status) throw new Error('incomplete table scan');
        if (token === 'end') {
            const result = root.createElement('span');
            result.setAttribute('data-table', status);
            status = undefined;
            return [result];
        }
        if (status !== 'missing') status = 'ambiguous';
        else status = sample(root, ...JSON.parse(token.slice(1)));
        return [];
    }
    return {queryAll, query(root, token) { return queryAll(root, token)[0] || null; }};
})()"""


def build_scan(
    scope: Page | FrameLocator, table: Locator, columns: list[int], rows: list[list[str]]
) -> Locator:
    # Keep selector separators in synthetic text out of Playwright's grammar.
    data = json.dumps([columns, rows], separators=(",", ":")).replace(">", r"\u003e")
    return (
        scope.locator("testence_table=start")
        .or_(table.locator("testence_table=r" + data))
        .or_(scope.locator("testence_table=end"))
    )


def sample(page: Page, scan: Locator, deadline: float) -> dict[str, Any]:
    last = None
    misses = 0
    while (left := deadline - time.monotonic()) > 0:
        try:
            status = scan.get_attribute("data-table", timeout=math.ceil(left * 1000))
        except PlaywrightTimeoutError:
            break
        except PlaywrightError:
            # Driver call logs can include the full synthetic selector argument.
            raise RuntimeError("table observation unavailable") from None
        if time.monotonic() > deadline:
            break
        if status and status.startswith("{"):
            result = json.loads(status)
            if not isinstance(result, dict):
                raise RuntimeError("invalid table snapshot")
            return result
        if status == "ambiguous":
            raise AssertionError("multiple tables match the target")
        if status not in {"missing", "hidden", "column", "span", "nested", "unsupported"} and (
            not status or not re.fullmatch(r"missing=\d+ unexpected=\d+ duplicates=\d+", status)
        ):
            raise RuntimeError("table observation unavailable")
        last = status
        remaining = (deadline - time.monotonic()) * 1000
        if remaining > 0:
            misses += 1
            page.wait_for_timeout(
                min(_poll_gap(misses), remaining / 2 if remaining > 8 else remaining)
            )
    if last is None:
        raise TimeoutError("no table sample within the deadline")
    raise AssertionError(f"table mismatch ({last})")
