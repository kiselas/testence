"""Receipt integrity checks for action-to-enabled timing, independent of Playwright."""

import pytest
from transition_report import OWNER, spans, steps


def sample():
    data = dict(
        run="archive",
        errors=[],
        pending=0,
        rows=[[11, 13, 150_000_000, 1_000_000, 40, 130, 1, 100]],
    )
    dashboard = dict(rows=[[11, 442, 3_000_000, 2, 0, 20, 40, 130, 1]])
    return data, dashboard, "archive", {11: (442, 50, 99)}


def test_total_preserves_both_steps_and_gap_and_bounds_read_trip():
    (row,) = spans(*sample())
    assert row == dict(
        host=150,
        click=50,
        enabled=99,
        link_to_input=20,
        input_to_button=60,
        link_to_button=80,
        remaining_min=24,
        remaining_max=31,
    )


@pytest.mark.parametrize(
    "index,value",
    [
        (0, 12),
        (1, 14),
        (2, 148_000_000),
        (3, 0),
        (3, True),
        (3, 100_000_000),
        (4, 41),
        (5, 129),
        (6, 2),
        (6, True),
        (7, 39),
        (7, 131),
        (7, float("nan")),
        (7, True),
    ],
)
def test_bad_row_cannot_contribute(index, value):
    data, *other = sample()
    data["rows"][0][index] = value
    with pytest.raises(AssertionError):
        spans(data, *other)


@pytest.mark.parametrize(
    "fault", ["errors", "pending", "owner", "duplicate", "missing", "archive", "clock"]
)
def test_damage_is_not_silently_truncated(fault):
    data, dom, run, pairs = sample()
    if fault == "errors":
        data["errors"] = [1]
    elif fault == "pending":
        data["pending"] = False
    elif fault == "owner":
        dom["rows"][0][1] = 460
    elif fault == "duplicate":
        data["rows"] *= 2
    elif fault == "missing":
        data["rows"] = []
    elif fault == "archive":
        data["run"] = "wrong"
    else:
        data["rows"][0][5] = dom["rows"][0][7] = 200
    with pytest.raises(AssertionError):
        spans(data, dom, run, pairs)


def fixture():
    items = []
    for i in range(4):
        event: dict[str, object] = dict.fromkeys(OWNER, "owner")
        event.update(
            case_id="banquets.ru.core-442",
            step=f"s{8 + i // 2}",
            seq=10 + i,
            depth=0,
            kind="step.end" if i % 2 else "step.start",
        )
        if i % 2:
            event.update(status="ok", children=0, duration_ms=3)
        items.append(event)
    items[0]["operation"] = dict(method="click", dispatch="not_called")
    items[1]["operation"] = dict(method="click", dispatch="returned")
    target = "role='button' name='Новый шаблон'"
    items[2].update(target=target, intent=f"expect {target} enabled")
    items[3]["fingerprint"] = dict(tag="button", role="button", text="Новый шаблон")
    return items


def test_position_joins_exactly_one_click_and_its_following_enabled_check():
    assert steps(fixture(), {11: (442, 2)}) == {11: (442, 3, 3)}


@pytest.mark.parametrize(
    "index,field,value",
    [
        (0, "operation", {"method": "click", "dispatch": "returned"}),
        (1, "status", "fail"),
        (2, "kind", "note"),
        (2, "weakenings", ["force"]),
        (2, "step", "s10"),
        (2, "intent", "click"),
        (2, "target", "wrong"),
        (3, "attempt_id", "two"),
        (3, "worker", "gw3"),
        (3, "proof_id", "another"),
        (3, "case_id", "other"),
        (3, "variant_id", "other"),
        (3, "depth", False),
        (3, "status", "fail"),
        (3, "children", 1),
        (3, "duration_ms", float("inf")),
        (3, "fingerprint", dict(tag="button", role="button", text="Создать банкет")),
    ],
)
def test_wrong_button_or_ownership_does_not_count(index, field, value):
    events = fixture()
    events[index][field] = value
    with pytest.raises(AssertionError):
        steps(events, {11: (442, 2)})
