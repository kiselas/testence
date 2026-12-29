"""CORE-457. Compare launch cost with a new browser context for every synthetic trial."""

from time import perf_counter

from playwright.sync_api import sync_playwright
from stand.probe_tabs import MODES, bundle, trial


def main() -> None:
    assets = bundle()
    with sync_playwright() as pw:
        for shared in (False, True, True, False):
            browser = None
            started = perf_counter()
            count = 0
            try:
                for guest in (False, True):
                    for mode in MODES:
                        if browser is None:
                            browser = pw.chromium.launch(headless=True)
                            count += 1
                        if browser.contexts:
                            raise RuntimeError("Previous context still open")
                        trial(browser, assets, guest=guest, mode=mode)
                        if browser.contexts:
                            raise RuntimeError("Unclosed probe context")
                        if not shared:
                            browser.close()
                            browser = None
            finally:
                if browser is not None:
                    browser.close()
            elapsed = perf_counter() - started
            print(f"shared={shared} launches={count} total={elapsed:.3f}", flush=True)


if __name__ == "__main__":
    main()
