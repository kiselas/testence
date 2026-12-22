"""CORE-286 Playwright microbenchmark. Only pure, same-card observations share a read."""

from statistics import median
from time import perf_counter

from learner_actor import ORIGIN
from learner_competency import RENEWAL
from playwright.sync_api import sync_playwright
from stand.probe_competency import ARGS, CARD, DATE, LINK, guidance, show
from stand.probe_learner import require


def read(page, paired):
    if paired:
        return page.evaluate(RENEWAL, ARGS)
    return {key: page.evaluate(RENEWAL, ARGS)[key] for key in ("due", "action")}


def measure(page):
    page.context.route(
        "**/*", lambda route: route.fulfill(content_type="text/html", body="<main></main>")
    )
    page.goto(ORIGIN + "/learning/competencies")
    guidance(page)
    for label, source, expected in (("ready", CARD, True), ("absent", "", False)):
        show(page, source)
        samples = [[], []]
        for _ in range(10):
            for paired in (False, True, True, False):
                start = perf_counter()
                for _ in range(10):
                    require(
                        read(page, paired) == {"due": expected, "action": expected},
                        "unexpected state",
                    )
                samples[paired].append((perf_counter() - start) * 100)
        one, two = map(median, samples)
        print(
            label,
            "separate/paired ms",
            round(one, 3),
            round(two, 3),
            "saving %",
            round(100 * (one - two) / one, 2),
        )  # noqa: T201
    # Deliberately change the appointment between two reads.
    show(page, CARD.replace(LINK, ""))
    first = page.evaluate(RENEWAL, ARGS)
    show(page, CARD.replace(DATE, ""))
    second = page.evaluate(RENEWAL, ARGS)
    require(
        first == {"due": True, "action": False} and second == {"due": False, "action": True},
        "split",
    )
    require(first["due"] and second["action"], "inconclusive sequential comparison")
    print("Sequential missed incompatible states, paired rejected both")  # noqa: T201


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", headless=True)
        try:
            measure(browser.new_page(locale="ru-RU", timezone_id="UTC"))
        finally:
            browser.close()
