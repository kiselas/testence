"""CORE-463 shaped Playwright experiment. Never emits Testence proof or calls NextDish."""

import json
import re
from statistics import median
from time import perf_counter

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

ROW = "section.banquet-panel article.banquet-row"
TITLES = {
    "heading": "Банкеты",
    "doc": "Вечер ND463",
    "state": "Дата обсуждается · 40 персон · В обсуждении",
    "sum": "16 770 ₽",
}
BUDGET = 300


def prepare(page, case):
    if case == "dashboard":
        page.set_content("<main><h1>Аналитика</h1></main>")
        return
    row = f"""<article class="banquet-row"><a>{TITLES["doc"]}</a>
             <p>{TITLES["state"]}</p><strong>{TITLES["sum"]}</strong></article>"""
    page.set_content(f"""<main class="banquet-page"><h1>Банкеты</h1>
             <section class="banquet-panel">{row}</section></main>""")
    page.evaluate(
        """scenario => {
        const heading = document.querySelector("h1"), row = document.querySelector("article");
        const sum = row.querySelector("strong");
        if (scenario === "duplicate") row.after(row.cloneNode(true));
        if (scenario === "hidden") row.querySelector("p").hidden = true;
        if (scenario === "wrong") sum.textContent += "0";
        if (scenario === "hidden_extra") {
            const duplicate = row.querySelector("a").cloneNode(true);
            duplicate.hidden = true;
            row.append(duplicate);
        }
        if (scenario === "split" || scenario === "delayed") {
            const original = sum.textContent;
            sum.textContent = "…";
            setTimeout(() => {
                if (scenario === "split") heading.textContent = "Аналитика";
                sum.textContent = original;
            },100);
        }
    }""",
        case,
    )


def predicates(page):
    row = page.locator(ROW)
    result = {}
    for key, css in [
        ("heading", "main.banquet-page h1"),
        ("count", None),
        ("doc", ROW + " a"),
        ("state", ROW + " p"),
        ("sum", ROW + " strong"),
    ]:
        field = page.locator(css) if css else row
        match = (
            field.filter(has_text=re.compile("^" + re.escape(TITLES[key]) + "$"), visible=True)
            if css
            else field
        )
        result[key] = (match, field.nth(1))
    return result


def group(page, rules):
    body = page.locator("body")
    for exists, extra in rules:
        body = body.filter(has=exists, has_not=extra)
    return body


def trial(page, case, combined):
    prepare(page, case)
    start = perf_counter()
    rules = predicates(page)
    failed = []
    if combined:
        try:
            group(page, rules.values()).wait_for(state="attached", timeout=BUDGET)
        except PlaywrightTimeoutError:
            # Counts after a timeout can diagnose but never reverse the timeout.
            failed = [key for key, rule in rules.items() if not group(page, [rule]).count()] or [
                "timeout"
            ]
    else:
        for key, rule in rules.items():
            try:
                group(page, [rule]).wait_for(state="attached", timeout=BUDGET)
            except PlaywrightTimeoutError:
                failed.append(key)
    return failed, round((perf_counter() - start) * 1000, 2)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", headless=True)
        try:
            page = browser.new_page()
            cases = {
                "ok": [],
                "delayed": [],
                "wrong": ["sum"],
                "hidden": ["state"],
                "hidden_extra": ["doc"],
                "duplicate": ["count", "doc", "state", "sum"],
                "dashboard": ["heading", "count", "doc", "state", "sum"],
            }
            for case, expected in cases.items():
                for combined in (False, True):
                    failed, _ = trial(page, case, combined)
                    if failed != expected:
                        raise ValueError(f"{case} {combined} {failed}")
            serial, _ = trial(page, "split", False)
            joined, _ = trial(page, "split", True)
            if not joined:
                raise ValueError("two different screens satisfied the group")
            print(json.dumps({"split_serial": serial, "split_combined": joined}), flush=True)  # noqa: T201
            for case in ("ok", "dashboard"):
                samples = [[], []]
                for i in range(10):
                    for mode in (i % 2, 1 - i % 2):
                        failed, elapsed = trial(page, case, bool(mode))
                        if failed != cases[case]:
                            raise ValueError(f"mismatch {case} {failed}")
                        samples[mode].append(elapsed)
                print(
                    json.dumps(
                        {
                            "case": case,
                            "serial_ms": samples[0],
                            "combined_ms": samples[1],
                            "median_gain_pct": round(
                                (1 - median(samples[1]) / median(samples[0])) * 100, 2
                            ),
                        }
                    ),
                    flush=True,
                )  # noqa: T201
        finally:
            browser.close()


if __name__ == "__main__":
    main()
