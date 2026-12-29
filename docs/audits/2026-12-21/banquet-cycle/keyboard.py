"""Compare targeted Enter dispatch on an isolated local page with independent event checks."""

import statistics
import time

from playwright.sync_api import Page, sync_playwright

FORM = """
<form onsubmit="event.preventDefault()">
<input id="amount" type="number" value="10000">
<button>Save</button>
</form>
<form onsubmit="event.preventDefault()">
<input id="neighbor" type="number" value="10000">
<button>Save</button>
</form>
<script>
const amount=document.querySelector('#amount')
const neighbor=document.querySelector('#neighbor')
const events=[]
addEventListener('keydown',e=>events.push([
  e.isTrusted, e.key==='Enter', e.target===amount, document.activeElement===amount
]),true)
addEventListener('submit',e=>events.push([e.isTrusted,e.target===amount.form]),true)
window.reset=redirect=>{
  document.activeElement.blur()
  events.length=0
  amount.onfocus=redirect ? ()=>neighbor.focus() : null
}
window.result=()=>events
</script>
"""
CORRECT = [[True, True, True, True], [True, True]]
REDIRECT = [[True, True, False, False], [True, False]]
SAMPLES = 20


def sample(page: Page, *, direct: bool, redirect: bool) -> float:
    page.evaluate("flag=>window.reset(flag)", redirect)
    target = page.locator("#amount")
    start = time.perf_counter_ns()
    if direct:
        target.press("Enter")
    else:
        target.focus()
        page.keyboard.press("Enter")
    elapsed = (time.perf_counter_ns() - start) / 1e6
    events = page.evaluate("window.result()")
    assert events == (REDIRECT if redirect else CORRECT), events
    return elapsed


def run() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            print("Chromium", browser.version)
            page = browser.new_page()
            page.set_content(FORM)
            for direct in (False, True):
                sample(page, direct=direct, redirect=False)
                sample(page, direct=direct, redirect=True)
                print(
                    "locator" if direct else "two calls", "focus redirection reached the other form"
                )
            readings = {False: [], True: []}
            for first in (False, True, True, False):
                pair = {}
                for direct in (first, not first):
                    batch = [sample(page, direct=direct, redirect=False) for _ in range(SAMPLES)]
                    readings[direct].extend(batch)
                    pair[direct] = round(sum(batch), 3)
                print("BA" if first else "AB", pair[False], pair[True])
            for direct, times in readings.items():
                print(
                    "B" if direct else "A",
                    "count",
                    len(times),
                    "mean",
                    round(statistics.mean(times), 3),
                    "median",
                    round(statistics.median(times), 3),
                    "p95",
                    round(sorted(times)[75], 3),
                )
        finally:
            browser.close()


if __name__ == "__main__":
    run()
