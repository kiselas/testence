"""Path accounting for the archived UTC clock and future monotonic captures."""

import json
from hashlib import sha256
from typing import Any

import pytest
from path_clock import corridor, offsets, wall_ns
from seek_pairs import compare
from test_seek_pairs import cases
from transition_report import OWNER


def files(folder):
    events = [
        dict(seq=i, kind="step." + state, proof_id="test", step=step)
        for i, (state, step) in enumerate(
            [
                ("start", "parent"),
                ("start", "child"),
                ("end", "child"),
                ("end", "parent"),
                ("start", "next"),
                ("end", "next"),
            ],
            1,
        )
    ]
    rows = [[3, 10, 10, {}], [4, 17, 7, {}], [6, 5, 5, {}]]
    raw = json.dumps(rows).encode()
    (folder / "step-clock.json").write_bytes(raw)
    data = dict(run=folder.name, clock=sha256(raw).hexdigest(), starts=[[3, 4], [4, 0], [6, 27]])
    return events, rows, data


def test_nested_completion_order_and_idle_time_are_preserved(tmp_path):
    events, rows, data = files(tmp_path)
    (tmp_path / "step-offsets.json").write_text(json.dumps(data))
    assert offsets(tmp_path, events, rows) == {1: 0, 2: 4, 3: 14, 4: 17, 5: 27, 6: 32}


@pytest.mark.parametrize(
    "damage",
    [
        "other_run",
        "other_clock",
        "other_steps",
        "missing",
        "extra",
        "unknown_key",
        "bool_offset",
        "decimal",
        "negative",
        "wrapped",
        "duplicate",
        "reverse",
        "wrong_child",
        "overflow",
        "early_sibling",
        "child_outside",
        "foreign",
        "no_origin",
    ],
)
def test_bad_clocks_cannot_improve_a_pair(tmp_path, damage):
    events, rows, data = files(tmp_path)
    starts = data["starts"]
    if damage == "other_run":
        data["run"] = "elsewhere"
    elif damage == "other_clock":
        data["clock"] = "0" * 64
    elif damage == "other_steps":
        rows[1][1] += 1
    elif damage == "missing":
        starts.pop()
    elif damage == "extra":
        starts.append([7, 40])
    elif damage == "unknown_key":
        data["extra"] = 1
    elif damage == "duplicate":
        starts[0][0] = 4
    elif damage == "reverse":
        starts.reverse()
    elif damage == "wrong_child":
        events[2]["step"] = "replacement"
    elif damage == "foreign":
        events[-1]["proof_id"] = "foreign"
    elif damage == "early_sibling":
        starts[-1][1] = 16
    elif damage == "no_origin":
        starts[1][1] = 1
    else:
        starts[0][1] = {
            "bool_offset": False,
            "decimal": 4.0,
            "negative": -1,
            "wrapped": [4],
            "overflow": 2**63,
            "child_outside": 8,
        }[damage]
    (tmp_path / "step-offsets.json").write_text(json.dumps(data))
    with pytest.raises((ValueError, AssertionError)):
        offsets(tmp_path, events, rows)


def wrapped():
    owner = dict.fromkeys(OWNER, "case")
    events: dict[int, dict[str, Any]] = {}
    for i, t in enumerate([0, 5, 20, 21, 24, 44, 47, 51], 1):
        events[i] = dict(owner, seq=i, ts=f"2026-12-26T01:02:03.{t:03}Z")
    events[1].update(kind="step.start", depth=0, step="s8", target=None)
    events[2].update(kind="step.end", depth=0, step="s8", status="ok", children=0)
    events[3].update(kind="step.start", depth=0, step="s9", target=None, intent="observe")
    events[4].update(kind="native.used", intent="observe")
    return events


def test_wrapper_is_inside_the_gap_and_not_a_fourth_step():
    events = wrapped()
    assert corridor(events, 6, 460, None) == dict(
        wall_path=51, wall_leaves=29, wall_before_click=19, wall_before_button=3
    )
    # Different clock, including submillisecond offsets. No UTC arithmetic.
    host = {1: 0, 2: 5000000, 3: 20000000, 5: 24100000, 6: 44100000, 7: 47300000, 8: 51300000}
    assert corridor(events, 6, 460, host) == dict(
        host_path=51.3, host_leaves=29, host_before_click=19.1, host_before_button=3.2
    )


@pytest.mark.parametrize(
    "index,field,value",
    [
        (1, "proof_id", "foreign"),
        (1, "seq", True),
        (1, "target", "injected"),
        (1, "step", "s7"),
        (2, "children", False),
        (2, "status", "fail"),
        (2, "depth", False),
        (3, "depth", 1),
        (3, "target", "button"),
        (3, "kind", "step.end"),
        (3, "step", "s10"),
        (4, "intent", "different"),
        (4, "kind", "other"),
        (4, "attempt_id", "other"),
        (4, "ts", "2026-12-26T01:02:03.019Z"),
        (6, "ts", "2026-12-26T01:02:03.048Z"),
    ],
)
def test_navigation_and_native_boundary_belong_to_the_menu(index, field, value):
    events = wrapped()
    events[index][field] = value
    with pytest.raises(AssertionError):
        corridor(events, 6, 460, None)


@pytest.mark.parametrize(
    "bad",
    [
        True,
        None,
        10,
        "",
        "2026-12-26T15:00:00Z",
        "2026-12-26T15:00:00.0011Z",
        "2026-12-26T15:00:00.001+01:00",
        "2026-14-26T15:00:00.001Z",
    ],
)
def test_wall_clock_requires_utc_milliseconds(bad):
    with pytest.raises((ValueError, AssertionError)):
        wall_ns(bad)


def paths(kind):
    data = cases()
    for row in data.values():
        row.update(
            {
                kind + "_path": 110,
                kind + "_before_click": 8,
                kind + "_before_button": 2,
                kind + "_leaves": 100,
            }
        )
    return data


@pytest.mark.parametrize("kind", ["host", "wall"])
def test_full_path_can_reverse_the_three_step_improvement(kind):
    a, b = paths(kind), paths(kind)
    b[460].update({kind + "_path": 205, kind + "_before_click": 103})
    b[442].update(
        {
            "seek": 23,
            "action": 43,
            "three": 93,
            kind + "_leaves": 93,
            kind + "_path": 113,
            kind + "_before_click": 18,
        }
    )
    b[443].update({kind + "_path": 108, kind + "_before_click": 6})
    b[444].update({kind + "_path": 106, kind + "_before_click": 4})
    result = compare(a, b)
    summary = result["full"]
    assert summary["first"] == [110, 205]
    assert summary["reversed_vs_three"] == summary["shorter_seek_slower_path"] == 1
    assert summary["other_seek_faster_path"] == summary["faster"] == (1 if kind == "wall" else 2)
    assert summary["unresolved"] == (21 if kind == "wall" else 20)
    assert result["fields"][kind + "_path"]["delta"] == -3


@pytest.mark.parametrize(
    "damage", ["mix", "missing", "extra", "nan", "wrong_total", "wrong_steps", "fractional_wall"]
)
def test_compare_requires_one_complete_clock(damage):
    a, b = paths("host"), paths("host")
    if damage == "mix":
        b = paths("wall")
    elif damage == "fractional_wall":
        a, b = paths("wall"), paths("wall")
        b[460].update(wall_path=110.1, wall_before_click=8.1)
    elif damage == "missing":
        for row in b.values():
            del row["host_before_button"]
    elif damage == "extra":
        a[460]["wall_path"] = 110
    elif damage == "wrong_steps":
        b[442].update(host_path=109, host_leaves=99)
    else:
        a[443]["host_path"] = float("nan") if damage == "nan" else 100
    with pytest.raises(AssertionError):
        compare(a, b)
