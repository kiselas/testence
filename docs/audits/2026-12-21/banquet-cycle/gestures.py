"""Time complete synthetic editor journeys, retaining every failure and the CSS delta."""

from time import perf_counter
from unittest.mock import patch

from banquet_selection import SWIPE, WANTED
from playwright.sync_api import sync_playwright
from stand.banquet_pan import Screen
from stand.probe_selection import Variant, bundle, require, trial


def main() -> None:
    assets = bundle()
    reference = {}
    original = Screen.swipe
    durations = []

    def measured(screen: Screen, moves: int) -> dict:
        start = perf_counter()
        result = original(screen, moves)
        durations.append(perf_counter() - start)
        return result

    with sync_playwright() as pw, patch.object(Screen, "swipe", measured):
        browser = pw.chromium.launch(headless=True)
        try:
            for moves in (8, 3, 3, 8):
                started = perf_counter()
                durations.clear()
                failures = []
                for guest in (False, True):
                    for inject in (False, True):
                        variant = Variant(guest=guest, inject=inject)
                        result = trial(browser, assets, variant, moves=moves)
                        require(result == reference.setdefault(variant, result), "Changed outcome")
                        require(
                            result["swipe"] == {**SWIPE, "vertical": not inject}, "Scroll control"
                        )
                        if inject:
                            clean = reference[Variant(guest=guest, inject=False)]
                            require(
                                result == {**clean, "swipe": result["swipe"]}, "Unrelated delta"
                            )
                        failures.append([k for k, v in WANTED.items() if result[k] != v])
                elapsed = perf_counter() - started
                print(
                    f"moves={moves} elapsed={elapsed:.3f} swipes={sum(durations):.3f} "
                    f"normal={sum(durations[::2]):.3f} failures={failures}",
                    flush=True,
                )
        finally:
            browser.close()


if __name__ == "__main__":
    main()
