"""Pair full navigation → menu → enabled paths. All times are durations in ms."""

import json
import re
import sys
from contextlib import redirect_stdout
from hashlib import sha256
from math import ceil, isfinite
from pathlib import Path
from statistics import median

import click_compare
import seek_report
from channel_module import transcript
from dashboard_report import samples, targets
from path_clock import check_path, corridor, offsets
from step_clock_check import validate
from step_sources import CAPTURES, read_capture, signature
from transition_report import OWNER, spans, steps

from testence.assurance import strict_step_edge
from testence.evidence import read_serial_ledger


def link_intervals(row, wire, dom):
    """Clip the two marker windows separately. They overlap, so never sum them."""
    lag = dom["link_to_input"]
    observed = dom["match_to_input"]
    assert 0 <= lag <= observed
    geometry = seek_report.partition(row, wire, lag)
    presence = seek_report.partition(row, wire, observed)
    matched = seek_report.marker(wire, observed)
    last = row["polls"][-1]["lookups"][0]
    # The observer samples the main document and may see the node after the
    # driver has already found it. Do not equate observation with insertion.
    before, after = matched.overlap(matched.begin, last["start"])
    assert geometry["gap_after_min"] <= presence["gap_after_min"]
    assert geometry["gap_after_max"] <= presence["gap_after_max"]
    return dict(
        polls=presence["polls"],
        cpu=presence["cpu"],
        lookup_work=presence["empty_lookups"] + presence["handle_lookup"],
        match_before_lookup_min=before / 1e6,
        match_before_lookup_max=after / 1e6,
        gap_after_match_min=presence["gap_after_min"],
        gap_after_match_max=presence["gap_after_max"],
        gap_after_geometry_min=geometry["gap_after_min"],
        gap_after_geometry_max=geometry["gap_after_max"],
        lookup_finished_before_match=int(last["end"] < matched.earliest),
    )


def navigation_cost(ops, watched):
    """Include the init script and its disposal in the observed path."""
    assert set(ops) == ({"goto", "other"} if watched else {"goto"})
    for key, (calls, elapsed, errors) in ops.items():
        assert all(type(v) is int for v in (calls, elapsed, errors))
        assert calls == (1 if key == "goto" else 2) and elapsed > 0 and not errors
    return ops["goto"][1] / 1e6, (ops["other"][1] / 1e6 if watched else 0)


def capture(suite, root, tag, arm):
    name = f"s8295-ch{tag}-pairedcss"
    folder = root / name.removesuffix("-pairedcss") / name
    events = read_serial_ledger(suite / "runs" / name)
    if arm == "archive":
        _, pinned, clocks, *_ = read_capture(suite, root, tag)
        assert events == pinned
    else:
        clocks = seek_report.load(folder, "step-clock.json")
    assert all(strict_step_edge(e) for e in events if e["kind"] in ("step.start", "step.end"))
    key = (
        signature(name, events, typed_hidden=arm != "archive"),
        sha256(transcript(events).encode()).digest(),
    )
    records = {e["seq"]: (e, own, ops) for e, own, ops, *_ in validate(events, clocks)}
    by_seq = {e["seq"]: e for e in events}
    if arm == "archive":
        assert not (folder / "step-offsets.json").exists()
        edges = None
    else:
        edges = offsets(folder, events, clocks)
    expected = targets(events, name)
    menu = steps(events, expected)
    assert len(menu) == 24 and next(iter(menu.values()))[0] == 460
    dom = {}
    if arm in ("native", "denser", "dom"):
        data = seek_report.load(folder, "dashboard-clock.json")
        samples(data, name, expected)
        transitions = seek_report.load(folder, "transition-clock.json")
        dom = dict(zip(menu, spans(transitions, data, name, menu), strict=True))
    else:
        assert arm in ("archive", "plain")
        assert not any(
            (folder / f).exists() for f in ("dashboard-clock.json", "transition-clock.json")
        )
    observed = {}
    if arm in ("native", "denser"):
        observed = seek_report.observations(folder, events, arm, "dashboard")
        assert list(observed) == list(menu)
        calls = {seq: (cost, marks) for seq, (_, _, cost, marks) in observed.items()}
    else:
        assert not (folder / "seek.json").exists()
        times, actions = click_compare.receipts(folder, events)
        calls = {e["seq"]: sample for e, sample in zip(actions, times, strict=True)}
    by_case = {}
    for seq, (case, click, enabled) in menu.items():
        cost, marks = calls[seq]
        assert marks["input"] == marks["attempt"] == 1 and not marks["retry"]
        e, own, ops = records[seq]
        # CORE-460 opens a wrapper between navigation and menu input.
        prev = seq - (4 if case == 460 else 2)
        g, go, actions0 = records[prev]
        assert all(g[k] == e[k] for k in OWNER)
        assert g["status"] == "ok" and g["children"] == 0
        goto, extra = navigation_cost(actions0, bool(dom))
        assert ops["click"][0] == 1 and ops["click"][2] == 0
        assert cost["seek"] <= cost.total() <= own
        assert e["duration_ms"] == click and records[seq + 2][0]["duration_ms"] == enabled
        button = records[seq + 2][1]
        entry = dict(
            goto=goto,
            navigation_other=extra,
            navigation=go / 1e6,
            seek=cost["seek"] / 1e6,
            action=own / 1e6,
            button=button / 1e6,
            three=(go + own + button) / 1e6,
        )
        entry.update(corridor(by_seq, seq, case, edges))
        if dom:
            obs = dom[seq]
            for k in (
                "host",
                "match_to_link",
                "match_to_input",
                "link_to_input",
                "input_to_button",
            ):
                entry[k] = obs[k]
            if observed:
                row, wire, _, _ = observed[seq]
                entry.update(link_intervals(row, wire, obs))
        assert case not in by_case
        by_case[case] = entry
    return key, by_case


BOUNDS = ("match_before_lookup", "gap_after_match", "gap_after_geometry")


def delta_bounds(rows, field):
    """Conservative change, right minus left. Preserve a possible zero crossing."""
    low, high = field + "_min", field + "_max"
    lower = upper = 0
    for a, b in rows:
        assert a[low] <= a[high] and b[low] <= b[high]
        lower += round(b[low] * 1_000_000) - round(a[high] * 1_000_000)
        upper += round(b[high] * 1_000_000) - round(a[low] * 1_000_000)
    return [lower / 1_000_000, upper / 1_000_000]


def compare(left, right):
    assert list(left) == list(right) and len(left) == 24 and next(iter(left)) == 460
    assert set(left) == set(range(442, 466)) and all(type(k) is int for k in (*left, *right))
    fields = left[460].keys() & right[460].keys()
    assert {"navigation", "seek", "action", "button", "three"} <= fields
    clock = check_path(left[460])
    for side in (left, right):
        for field in BOUNDS:
            assert (field + "_min" in side[460]) == (field + "_max" in side[460])
        for row in side.values():
            assert row.keys() == side[460].keys()
            assert all(type(v) in (float, int) and isfinite(v) and v >= 0 for v in row.values())
            assert check_path(row) == clock
            for field in BOUNDS:
                if field + "_min" in row:
                    assert row[field + "_min"] <= row[field + "_max"] <= row["seek"]
            assert row["seek"] <= row["action"]
            assert (
                abs(sum(row[k] for k in ("navigation", "action", "button")) - row["three"]) < 1e-6
            )
    rows = [(left[c], right[c]) for c in left if c != 460]

    def change(a, b, k):
        return round(b[k] - a[k], 6)

    result = {}
    for k in sorted(fields):
        if k.endswith(("_min", "_max")):
            continue
        a, b = ([r[j][k] for r in rows] for j in (0, 1))
        changes = [change(x, y, k) for x, y in rows]
        result[k] = dict(
            first_delta=change(left[460], right[460], k),
            totals=[round(sum(v), 3) for v in (a, b)],
            p95=[round(sorted(v)[ceil(0.95 * len(v)) - 1], 3) for v in (a, b)],
            delta=round(sum(changes), 3),
            median_abs_delta=round(median(map(abs, changes)), 3),
            lower=sum(n < 0 for n in changes),
        )
    full = {}
    if clock is not None:
        path = f"{clock}_path"
        # A difference between two durations uses four millisecond stamps.
        # Without clock adjustment the combined rounding uncertainty is 2 ms.
        tolerance = 2 if clock == "wall" else 0
        changes = [change(a, b, path) for a, b in rows]
        faster = [change(a, b, "seek") < 0 for a, b in rows]
        three = [change(a, b, "three") for a, b in rows]
        full = dict(
            clock=clock,
            first=[left[460][path], right[460][path]],
            resolution_margin_ms=tolerance,
            faster=sum(x < -tolerance for x in changes),
            slower=sum(x > tolerance for x in changes),
            unresolved=sum(abs(x) <= tolerance for x in changes),
            shorter_seek_slower_path=sum(
                short and x > tolerance for short, x in zip(faster, changes, strict=True)
            ),
            other_seek_faster_path=sum(
                not short and x < -tolerance for short, x in zip(faster, changes, strict=True)
            ),
            reversed_vs_three=sum(
                abs(x) > tolerance and x * y < 0 for x, y in zip(changes, three, strict=True)
            ),
        )
    return dict(
        fields=result,
        full=full,
        bounds={
            field: dict(
                first_delta=delta_bounds([(left[460], right[460])], field),
                delta=delta_bounds(rows, field),
            )
            for field in BOUNDS
            if field + "_min" in fields
        },
        shorter_seek_only=sum(
            change(a, b, "seek") < 0 and change(a, b, "three") >= 0 for a, b in rows
        ),
        shorter_path_only=sum(
            change(a, b, "seek") >= 0 and change(a, b, "three") < 0 for a, b in rows
        ),
    )


def study(suite, root, series):
    if not __debug__:
        raise RuntimeError("Enable validation")
    if series == "archive":
        sources = {tag: (tag, "archive") for tag in CAPTURES}
        pairs = [("y", "z"), ("aa", "ab"), ("ac", "ad")]
    else:
        assert re.fullmatch("seek508[0-9a-f]{8}", series)
        sources = {
            side: (series + side, mode)
            for side, mode in zip(
                "gabcdefh",
                ("plain", "dom", "native", "denser", "denser", "native", "dom", "plain"),
                strict=True,
            )
        }
        pairs = [("b", "c"), ("e", "d"), ("g", "a"), ("h", "f"), ("a", "b"), ("f", "e")]
    runs = {side: capture(suite, root, *args) for side, args in sources.items()}
    assert len({key for key, _ in runs.values()}) == 1
    return {f"{a}-{b}": compare(runs[a][1], runs[b][1]) for a, b in pairs}


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        summary = study(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
    print(json.dumps(summary, indent=2, allow_nan=False))
