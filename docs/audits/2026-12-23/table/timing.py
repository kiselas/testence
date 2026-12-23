"""Rotate three readers on the same static table. Never record cell contents."""

import json
import statistics
from collections import Counter
from time import perf_counter

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

COLS = [1, 2, 4]
TARGET = Target("css", "section table")
CELL = """el=>el.checkVisibility({opacityProperty:true,visibilityProperty:true})
    && el.getClientRects().length ? el.innerText.trim() : null"""
BATCH = """([columns,rows])=>{
    const tables = document.querySelectorAll('section table');
    if (tables.length !== 1) return false;
    const elements = tables[0].querySelectorAll('tbody tr');
    if (elements.length !== rows.length) return false;
    const expected = new Map();
    for (const row of rows) {
        const key = JSON.stringify(row);
        expected.set(key,(expected.get(key)||0)+1);
    }
    for (const row of elements) {
        const key = JSON.stringify(columns.map(i => (__CELL__)(row.cells[i-1])));
        const count = expected.get(key);
        if (!count) return false;
        expected.set(key, count-1);
    }
    return true;
}""".replace("__CELL__", CELL)


def bench(engine, size):
    page = engine.native_page()
    rows = [
        [f"Team {n // 3}", ["Done", "Learning", "New"][n % 3], ["1 / 1", "1 / 3", "0 / 1"][n % 3]]
        for n in range(size)
    ]
    body = "".join(
        f"<tr><td>{name}</td><td><span>{state}</span></td><td>date</td><td>{progress}</td></tr>"
        for name, state, progress in reversed(rows)
    )
    page.set_content(f"<section><table><tbody>{body}</tbody></table></section>")
    table = page.locator(TARGET.value)
    items = table.locator("tbody tr")
    expected = Counter(map(tuple, rows))

    def sequential():
        if table.count() != 1 or items.count() != size:
            return False
        actual = Counter(
            tuple(items.nth(i).locator("td").nth(c - 1).evaluate(CELL) for c in COLS)
            for i in range(size)
        )
        return actual == expected

    def custom():
        return page.evaluate(BATCH, [COLS, rows])

    def builtin():
        return engine.expect_table(TARGET, COLS, rows, 3000)["tag"] == "table"

    readers = [sequential, custom, builtin]
    samples = {f.__name__: [] for f in readers}
    for i in range(10):
        k = i % len(readers)
        for f in readers[k:] + readers[:k]:
            start = perf_counter()
            ok = f()
            elapsed = (perf_counter() - start) * 1000
            if ok is not True:
                raise ValueError(f"{f.__name__} failed on correct data")
            if i:
                samples[f.__name__].append(round(elapsed, 3))

    # Same row count, wrong progress. All three readers must see the defect.
    items.first.locator("td").nth(3).evaluate("el=>el.innerText='9 / 9'")
    if sequential() or custom():
        raise ValueError("baseline reader missed changed progress")
    try:
        engine.expect_table(TARGET, COLS, rows, 500)
    except AssertionError as exc:
        if "missing=1 unexpected=1" not in str(exc):
            raise
    else:
        raise ValueError("table reader missed changed progress")
    print(
        json.dumps(
            {
                "size": size,
                "samples_ms": samples,
                "median_ms": {k: statistics.median(v) for k, v in samples.items()},
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    browser = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        browser.start()
        for n in (3, 25, 100):
            bench(browser, n)
    finally:
        browser.stop()
