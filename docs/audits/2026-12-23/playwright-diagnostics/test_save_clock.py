"""Laboratory controls for pairedcss. The DOM observer cannot supply UI evidence."""

import json
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from time import perf_counter_ns
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from dashboard_clock import DASHBOARD
from hidden_contract import CONTEXT_CASE, HIDDEN, OWNER, PREFIX, operation, verify
from playwright.sync_api import sync_playwright
from save_clock import SaveClock, sample
from save_report import bounds, marks, observer_cost

from testence.timing_waits import summarize_operations

MS = 1_000_000
EDGES = {1: 0, 2: 40 * MS, 3: 41 * MS, 4: 122 * MS, 5: 123 * MS, 7: 130 * MS}
MARK = [7, MS, 3 * MS, 102 * MS, 22 * MS, 2]


def test_p95_of_paired_changes_and_change_in_p95_are_distinct():
    a = [MS] * 41 + [10 * MS] * 3
    b = a[::-1]
    same = dict(native=[20 * MS] * 44, calls=[1] * 44)
    cost = observer_cost(dict(same, path=a), dict(same, path=b))
    assert cost["path"] == dict(total=0, median=0, p95=9)
    assert cost["p95_path_change"] == 0 and cost["calls"] == 0


def test_bounded_mapping_keeps_host_latency_and_page_duration_separate():
    assert bounds(MARK, 7, EDGES, 120 * MS) == {
        "click_to_close": 80 * MS,
        "read": 2 * MS,
        "lag_min": 8 * MS,
        "lag_max": 12 * MS,
        "detached": 1,
    }
    mixed = bounds([*MARK[:4], 12 * MS, 1], 7, EDGES, 120 * MS)
    assert (mixed["lag_min"], mixed["lag_max"], mixed["detached"]) == (-2 * MS, 2 * MS, 0)


@pytest.mark.parametrize(
    "index,value",
    [
        (0, 8),
        (0, 7.0),
        (1, -1),
        (2, MS),
        (2, True),
        (2, 60_000 * MS),
        (3, 2 * MS),
        (3, 140 * MS),
        (3, 80 * MS),
        (4, -1),
        (4, 110 * MS),
        (5, 0),
        (5, True),
    ],
)
def test_bad_mark_or_unrelated_click_cannot_be_joined(index, value):
    mark = MARK.copy()
    mark[index] = value
    with pytest.raises(AssertionError):
        bounds(mark, 7, EDGES, 120 * MS)


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        {},
        [1, 2, 1],
        [True, 0, 1],
        [1, 0, False],
        [1, 0, 3],
        [float("inf"), 1, 1],
        [2, 1, "private"],
        [2, 1, 1, {}],
        [2, -1, 1],
        [1, float("nan"), 1],
    ],
)
def test_page_data_must_be_only_two_durations_and_a_reason(value):
    with pytest.raises(ValueError):
        sample(value)


@pytest.mark.parametrize(
    "damage", ["clock", "run", "extra", "errors", "truncated", "appended", "wrong_arm"]
)
def test_marks_require_the_bound_clock_and_all_rows(tmp_path, damage):
    (tmp_path / "step-clock.json").write_bytes(b"[]")
    row = dict(run=tmp_path.name, clock=sha256(b"[]").hexdigest(), errors=[], rows=[MARK])
    dest = tmp_path / "save-clock.json"
    dest.write_text(json.dumps(row), encoding="utf-8")
    assert marks(tmp_path, True, [7]) == {7: MARK}
    if damage == "truncated":
        row["rows"] = []
    elif damage == "appended":
        row["rows"] = [MARK, MARK]
    elif damage != "wrong_arm":
        row[damage] = "unexpected"
    dest.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises((AssertionError, ValueError)):
        marks(tmp_path, damage != "wrong_arm", [7])


def event(status="ok", step="s62"):
    return SimpleNamespace(
        seq=7,
        payload=dict(
            case_id=PREFIX + "452", step=step, status=status, operation=dict(method="expect_text")
        ),
    )


@pytest.mark.parametrize("problem", ["bad", "fail", "lost"])
def test_bad_measurement_records_only_position_without_retry(problem):
    with ExitStack() as stack:
        clock = SaveClock(stack)
        page = Mock()
        clock.page = page
        page.evaluate.return_value = "private"
        if problem == "lost":
            page.evaluate.side_effect = RuntimeError("private")
        clock.after(event(step="s61"), perf_counter_ns())
        page.evaluate.assert_not_called()
        clock.after(event(status="fail" if problem == "fail" else "ok"), perf_counter_ns())
        assert page.evaluate.call_count == int(problem != "fail")
        assert not clock.rows and clock.errors == [7]


def fixture():
    token = "context"
    events = [
        dict(
            kind="step.start",
            case_id=CONTEXT_CASE,
            step="s2",
            operation=dict(method="click", browser_context=token),
        )
    ]
    cases: Counter[str] = Counter()
    for (case, step), target in HIDDEN.items():
        fields: dict[str, Any] = dict.fromkeys(OWNER, "scope")
        fields.update(case_id=case, depth=0, step=step)
        for kind in ("step.start", "step.end"):
            row = dict(
                fields, kind=kind, seq=len(events) + 1, operation=operation(fields, kind, token)
            )
            if kind == "step.start":
                row.update(target=target, intent=f"expect {target} gone")
            else:
                row.update(
                    status="ok", children=0, fingerprint_status="empty", fingerprint_read_us=50
                )
            events.append(row)
        cases[case] += 1
    for case, n in cases.items():
        row = dict.fromkeys(OWNER, "scope")
        items = [dict(op="expect_hidden", ms=5.0, ok=True, hidden_probes=(0, 0, 0))] * n
        row.update(
            kind="test.waits",
            case_id=case,
            by_op=summarize_operations(items),
            ops=n,
            waited_ms=5 * n,
        )
        events.append(row)
    return events


@pytest.mark.parametrize(
    "damage",
    [
        "method",
        "producer",
        "engine_type",
        "dispatch",
        "browser_context",
        "missing",
        "fingerprint",
        "weakenings",
        "duplicate",
        "owner",
        "waits",
        "hidden_probes",
        "depth",
        "timing",
        "removed",
    ],
)
def test_new_schema_cannot_be_satisfied_by_cardinality_alone(damage):
    events = fixture()
    assert verify(events, typed=True)[0] == "context"
    if damage == "missing":
        events[1].pop("operation")
    elif damage == "fingerprint":
        events[2]["fingerprint_status"] = "error"
    elif damage == "weakenings":
        events[2]["weakenings"] = ["fast-actionability"]
    elif damage == "duplicate":
        events.insert(1, events[1])
    elif damage == "owner":
        events[2]["proof_id"] = "other"
    elif damage == "waits":
        events.pop()
    elif damage == "hidden_probes":
        events[-1]["by_op"]["expect_hidden"].pop("hidden_probes")
    elif damage == "depth":
        events[2]["depth"] = False
    elif damage == "timing":
        events[2]["fingerprint_read_us"] = True
    elif damage == "removed":
        del events[1:3]
    else:
        events[2]["operation"][damage] = "unexpected"
    with pytest.raises((AssertionError, KeyError, ValueError)):
        verify(events, typed=True)


def test_playwright_reload_detach_close_and_untrusted_click():
    with sync_playwright() as pw, ExitStack() as stack:
        browser = pw.chromium.launch(headless=True)
        stack.callback(browser.close)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(
                content_type="text/html; charset=utf-8",
                body="""<dialog open class="serving-dialog"><form><button class="primary" type="submit">Сохранить</button></form></dialog>
            <script>document.querySelector("form").onsubmit=e=>{
              e.preventDefault(); const d=document.querySelector("dialog");
              if(window.drop)d.remove();else d.close()
            }</script>""",
            ),
        )
        clock = SaveClock(stack)
        page.goto(DASHBOARD)
        page.evaluate("document.querySelector('button').click()")
        clock.after(event(), perf_counter_ns())
        assert not clock.rows and clock.errors == [7]
        for remove in (False, True):
            page.reload()
            page.evaluate("drop => window.drop=drop", remove)
            page.locator("button").click()
            page.locator("dialog[open]").wait_for(state="hidden")
            clock.after(event(), perf_counter_ns())
            assert clock.rows[-1][-1] == (2 if remove else 1)
            assert page.evaluate("window.__testenceSave523()") is None
        assert len(clock.rows) == 2 and clock.errors == [7]
