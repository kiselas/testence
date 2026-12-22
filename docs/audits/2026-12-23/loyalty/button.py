"""CORE-299 readiness control. Local DOM only, no product or authentication."""

import json
from time import perf_counter

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

LABEL = "Запросить подтверждение"
BUTTON = Target("css", "button")
SETUP = """mode => {
  document.body.innerHTML = '<span>Доступна</span><button>Запросить подтверждение</button>'
  const button = document.querySelector("button")
  if (mode === "wrong") button.textContent = "Отменить"
  if (mode === "hidden") button.hidden = true
  if (mode === "spent") document.querySelector("span").textContent = "Погашена"
  if (["delayed", "replace", "blocked"].includes(mode)) button.disabled = true
  if (!["delayed", "replace"].includes(mode)) return
  let frames = 6
  function ready() {
    if (--frames) return requestAnimationFrame(ready)
    const fresh = mode === "replace" ? button.cloneNode(true) : button
    if (fresh !== button) button.replaceWith(fresh)
    fresh.disabled = false
  }
  requestAnimationFrame(ready)
}"""
SNAPSHOT = """label => {
  const b = document.querySelector("button")
  return document.querySelectorAll("button").length === 1 &&
    b.checkVisibility({visibilityProperty: true}) && !b.matches(":disabled") &&
    b.innerText === label && document.querySelector("span").innerText === "Доступна"
}"""


def main() -> None:
    engine = PlaywrightCdpEngine(
        "http://127.0.0.1:15158", headed=False, browser_channel="chromium", timeout_ms=900
    )
    engine.start()
    try:
        page = engine.native_page()
        page.set_content("<body></body>")
        for mode in ("ready", "delayed", "replace", "wrong", "hidden", "spent", "blocked"):
            page.evaluate(SETUP, mode)
            immediate = page.locator("button").is_enabled()
            start = perf_counter()
            enabled = True
            try:
                engine.expect_enabled(BUTTON)
            except AssertionError:
                if mode != "blocked":
                    raise
                enabled = False
            elapsed = round(1000 * (perf_counter() - start), 1)
            accepted = enabled and page.evaluate(SNAPSHOT, LABEL)
            print(
                json.dumps(
                    dict(
                        mode=mode,
                        immediate=immediate,
                        enabled=enabled,
                        accepted=accepted,
                        ms=elapsed,
                    )
                )
            )
            if accepted != (mode in ("ready", "delayed", "replace")) or (
                mode == "blocked" and enabled
            ):
                raise RuntimeError(mode)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
