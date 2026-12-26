"""Private browser controls for the observer. No NextDish server or credentials."""

import json
import sys
from pathlib import Path

from dashboard_clock import DASHBOARD, LOGIN, observe
from playwright.sync_api import sync_playwright

from testence.evidence import EvidenceWriter

HEADING = "<h1>Аналитика</h1>"
LINK = '<a href="/banquets" onclick="event.preventDefault()">Меню</a>'


def html(mode, url):
    prefix = '<!doctype html><meta charset="utf-8">'
    if url == LOGIN:
        body = HEADING if mode == "stale" else ""
        if mode == "hidden":
            content = "<h1 hidden>Аналитика</h1>"
        elif mode == "wrong":
            content = "<h1>Другое</h1>"
        else:
            content = HEADING
        return (
            prefix
            + body
            + f"""<button onclick="document.querySelector('main').innerHTML =
            '{content}'">Войти</button><main></main>"""
        )
    assert url == DASHBOARD
    return prefix + LINK * (2 if mode == "duplicate" else 1)


def exercise(browser, folder, mode):
    folder.mkdir()
    context = browser.new_context(service_workers="block")
    try:

        def local(route):
            url = route.request.url
            if url not in (LOGIN, DASHBOARD):
                route.abort()
                return
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html(mode, url))

        context.route("**/*", local)
        page = context.new_page()
        page.set_default_timeout(3000)
        with EvidenceWriter(folder, run_id="control", worker="") as writer, observe(folder):

            def mark(kind, step):
                writer.emit(kind, step=step, case_id="banquets.ru.core-442", status="ok")

            mark("step.start", "s1")
            page.goto(LOGIN, wait_until="domcontentloaded")
            mark("step.end", "s1")
            page.get_by_role("button", name="Войти", exact=True).click()
            mark("step.start", "s6")
            if mode not in ("hidden", "wrong", "stale"):
                page.get_by_role("heading", name="Аналитика", exact=True).wait_for(state="visible")
            if mode == "replace":
                page.evaluate(
                    "() => {const h=document.querySelector('h1'); h.replaceWith(h.cloneNode(true))}"
                )
            if mode == "reinsert":
                page.evaluate(
                    "() => {const h=document.querySelector('h1'); h.remove(); document.body.append(h)}"
                )
            mark("step.end", "s6")
            mark("step.start", "s7")
            page.goto(DASHBOARD, wait_until="domcontentloaded")
            mark("step.end", "s7")
            mark("step.start", "s8")
            link = page.locator("a")
            if mode == "untrusted":
                link.evaluate("a => a.click()")
            elif mode != "missing":
                # Only the negative duplicate control targets one of two nodes.
                if mode == "duplicate":
                    link.first.click()
                else:
                    link.click()
                if mode == "twice":
                    link.click()
            mark("step.end", "s8")
    finally:
        context.close()
    result = json.loads((folder / "dashboard-clock.json").read_text(encoding="utf-8"))
    assert not result["pending"]
    valid = (
        [1, 2]
        if mode == "ok"
        else [2]
        if mode in ("hidden", "wrong", "stale", "replace", "reinsert")
        else [1]
    )
    assert [row[3] for row in result["rows"]] == valid
    assert len(result["errors"]) == 2 - len(valid)
    for _, case, elapsed, kind, begin, first, end, read, count in result["rows"]:
        assert case == 442 and elapsed > 0 and count == 1
        assert 0 <= begin <= first <= end <= read
        assert (begin > 0 and end == read) if kind == 1 else begin == 0


def main(root):
    root.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for mode in (
                "ok",
                "hidden",
                "wrong",
                "stale",
                "replace",
                "reinsert",
                "duplicate",
                "untrusted",
                "missing",
                "twice",
            ):
                exercise(browser, root / mode, mode)
                print("checked", mode)
        finally:
            browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    main(Path(sys.argv[1]))
