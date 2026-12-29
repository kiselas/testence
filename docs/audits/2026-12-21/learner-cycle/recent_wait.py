"""Synthetic Playwright probe for two visible sibling titles. Does not issue Testence evidence."""

import re
from statistics import median
from time import perf_counter

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

NAMES = ("Передача ключей ND058", "Сверка кассы ND058")
LIMIT = 500


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def setup(page, case):
    first, second = NAMES
    if case == "reverse":
        first, second = second, first
    if case == "suffix":
        second += "0"
    if case == "split":
        second = "pending"
    hidden = "hidden" if case == "hidden" else ""
    extra = f"<strong>{first}</strong>" if case == "duplicate" else ""
    page.set_content(f"""<main><button><strong>{first}</strong>{extra}</button>
                 <button><strong {hidden}>{second}</strong></button></main>""")
    if case == "split":
        page.evaluate(
            """next=>{setTimeout(()=>{
              const [one,two]=document.querySelectorAll('strong');
              one.textContent='old'; two.textContent=next;
        },160)}""",
            NAMES[1],
        )


def trial(page, case, together):
    setup(page, case)
    root = page.locator("main")
    checks = []
    for i, title in enumerate(NAMES, 1):
        field = page.locator(f"button:nth-child({i}) > strong:only-child")
        checks.append(
            field.filter(has_text=re.compile(rf"^\s*{re.escape(title)}\s*$"), visible=True)
        )
    start = perf_counter()
    if together:
        group = root.filter(has=checks[0]).filter(has=checks[1])
        try:
            group.wait_for(state="visible", timeout=LIMIT)
        except PlaywrightTimeoutError:
            # Timeouts are always failures, even if a later diagnostic read sees a match.
            lost = [i for i, field in enumerate(checks, 1) if root.locator(field).count() != 1]
            return lost or ["timeout"], (perf_counter() - start) * 1000
        lost = []
    else:
        lost = []
        for i, field in enumerate(checks, 1):
            try:
                root.locator(field).wait_for(state="visible", timeout=LIMIT)
            except PlaywrightTimeoutError:
                lost.append(i)
    return lost, (perf_counter() - start) * 1000


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        try:
            page = browser.new_page()
            for together in (False, True):
                check(not trial(page, "base", together)[0], "warmup")
            cases = {
                "base": [],
                "reverse": [1, 2],
                "suffix": [2],
                "hidden": [2],
                "duplicate": [1],
                "split": [1],
            }
            for case, want in cases.items():
                samples = [[], []]
                for _ in range(3 if case == "base" else 1):
                    for together in (False, True, True, False):
                        lost, ms = trial(page, case, together)
                        if case == "split" and not together:
                            check(lost == [], "inconclusive split timing")
                        else:
                            check(lost == want, f"{case} {together} {lost}")
                        samples[together].append(ms)
                print(
                    case,
                    "separate/group ms",
                    *(round(median(v), 2) for v in samples),
                    "lost",
                    want,
                    "separate missed split" if case == "split" else "",
                )  # noqa: T201
        finally:
            browser.close()


if __name__ == "__main__":
    main()
