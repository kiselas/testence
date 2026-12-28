"""Direct laboratory controls. Use the pairedcss interpreter and explicit pytest path."""

from contextlib import ExitStack

import pytest
from dashboard_report import lag_bounds, lag_summary
from dashboard_windows import HEADING, HeadingWindows
from playwright.sync_api import Error

from testence.engine import Target, playwright_cdp
from tests.test_text_wait_budget import Probe

TARGET = Target("role", "heading", name="Аналитика")
START = dict(
    case_id="banquets.ru.core-442",
    step="s6",
    proof_id="one",
    attempt_id="first",
    variant_id="default",
    depth=0,
    weakenings=[],
    target=HEADING,
)


def measured(monkeypatch, changes=None, mode="joined", **clock):
    locator = Probe(monkeypatch, **clock)
    locator.engine._scope = locator
    windows = HeadingWindows(mode)
    windows.start(30, {**START, **(changes or {})}, locator)
    return locator, windows


@pytest.mark.parametrize(("mode", "expected"), [("split", [100, 100, 100]), ("joined", [100, 200])])
def test_one_exact_heading_only(monkeypatch, mode, expected):
    locator, windows = measured(monkeypatch, mode=mode, ready=230, overhead=4)
    baseline = playwright_cdp._VISIBILITY_WINDOWS
    with ExitStack() as patches:
        windows.install(patches)
        locator.engine.expect_visible(TARGET, timeout_ms=1000)
        assert locator.budgets == expected
        windows.finish(31, windows.confirmed + 10_000_000)
        assert windows.rows == [
            [
                31,
                len(expected) - 1,
                sum(expected[:-1]),
                104000 * (len(expected) - 1),
                30,
                expected,
                10_000_000,
            ]
        ]
        assert windows.errors == 0
        locator.now = 0
        locator.budgets.clear()
        locator.engine.expect_visible(TARGET, timeout_ms=1000)
        assert locator.budgets == [100, 100, 100]
    assert playwright_cdp._VISIBILITY_WINDOWS is baseline


@pytest.mark.parametrize(
    "change",
    [
        dict(case_id="other"),
        dict(step="s7"),
        dict(proof_id=""),
        dict(attempt_id=""),
        dict(variant_id="other"),
        dict(depth=1),
        dict(depth=False),
        dict(weakenings=["force"]),
        dict(target=HEADING + " substring"),
    ],
)
def test_other_calls_keep_default_windows(monkeypatch, change):
    locator, windows = measured(monkeypatch, change, ready=230)
    with ExitStack() as patches:
        windows.install(patches)
        locator.engine.expect_visible(TARGET, timeout_ms=1000)
    assert locator.budgets == [100, 100, 100] and not windows.rows
    assert windows.current is None


@pytest.mark.parametrize("wrong", ["page", "target", "duplicate", "aborted", "nested"])
def test_unusable_heading_cannot_change_later_wait(monkeypatch, wrong):
    locator, windows = measured(monkeypatch, ready=230)
    target = TARGET
    with ExitStack() as patches:
        windows.install(patches)
        if wrong == "page":
            locator.engine._scope = object()
        elif wrong == "target":
            target = Target("role", "heading", name="Аналитика", exact=False)
        elif wrong == "duplicate":
            locator.engine.expect_visible(TARGET, timeout_ms=1000)
            locator.now = 0
            locator.budgets.clear()
        elif wrong == "aborted":
            windows.abort()
        else:
            windows.start(31, dict(START, step="s7", depth=1), locator)
        locator.engine.expect_visible(target, timeout_ms=1000)
        assert windows.errors > 0 and locator.budgets == [100, 100, 100]


@pytest.mark.parametrize("error", ["strict mode violation", "Target closed"])
def test_no_retry_of_non_timeout(monkeypatch, error):
    locator, windows = measured(monkeypatch, failure=Error(error))
    with ExitStack() as patches:
        windows.install(patches)
        with pytest.raises(Error, match=error):
            locator.engine.expect_visible(TARGET, timeout_ms=1000)
        windows.abort()
        assert locator.budgets == [100] and windows.errors and not windows.rows
        assert tuple(windows) == windows.normal


@pytest.mark.parametrize(("trace", "budget"), [(True, 1000), (False, 320)])
def test_unmeasured_single_call_is_not_an_experiment(monkeypatch, trace, budget):
    locator, windows = measured(monkeypatch, ready=120)
    locator.engine._tracing = trace
    with ExitStack() as patches:
        windows.install(patches)
        locator.engine.expect_visible(TARGET, timeout_ms=budget)
        windows.finish(31, 100)
    assert locator.budgets == [budget] and not windows.rows and windows.errors


@pytest.mark.parametrize(("delta", "expected"), [(16, (4, 6)), (11, (-1, 1)), (7, (-5, -3))])
def test_durations_preserve_signed_uncertainty(delta, expected):
    assert lag_bounds(delta, 2, 10_000_000) == expected


@pytest.mark.parametrize(
    ("delta", "trip", "tail"), [(float("nan"), 1, 1), (1, 0, 1), (1, 1, True), (1, 1, 0)]
)
def test_no_missing_clock_is_silently_zero(delta, trip, tail):
    with pytest.raises(AssertionError):
        lag_bounds(delta, trip, tail)


def test_all_headings_count_including_first_and_immediate_success():
    data = {"rows": [[i, int(i > 10), 0, 0, i - 1, [], 10_000_000] for i in range(24)]}
    rows = {i: (100, i, 2) for i in range(24)}
    assert lag_summary(data, rows) == dict(
        p50_p95_lower_ms=[-0.5, 10],
        p50_p95_upper_ms=[1.5, 12],
        observer_later=10,
        uncertain_order=3,
        reached_second_window=13,
    )
