"""Private Playwright 1.62 experiment. The menu observer is not a test oracle."""

import json
import sys
from math import ceil, isfinite
from pathlib import Path
from statistics import median

import click_compare as clicks
from dashboard_report import samples, targets

from testence.evidence import read_serial_ledger


def number(value):
    assert type(value) is int and 0 <= value < 2**53
    return value


def schedule(row, mode):
    assert mode in ("native", "denser") and number(row["loops"]) == 1
    assert row["eligible"] is True
    budget = number(row["budget"])
    assert budget == number(row["timeout"]) and budget >= 500
    normal = [20, 50, 100, 100] + ([500] if budget >= 2500 else [])
    dense = [20, 50, 50, 50, 100] + ([100, 100, 100, 100, 100, 500] if budget >= 2500 else [])
    assert [number(x) for x in row["native"]] == normal
    assert [number(x) for x in row["used"]] == (normal if mode == "native" else dense)


def partition(row, driver, lag):
    """Split only the interval ending at the first pointer attempt."""
    assert row["ok"] is True and driver["safe"] is True
    events = driver["events"]
    assert number(row["id"]) == number(driver["id"]) > 0
    assert events[0] == ["begin", number(row["begin"])] and events[-1] == [
        "end",
        number(row["end"]),
    ]
    (attempt,) = [t for k, t in events if k == "attempt"]
    assert number(row["attempt"]) == attempt
    # The trusted event should be delivered within the logged input call.
    (dispatch,) = [t for k, t in events if k == "input"]
    (done,) = [t for k, t in events if k == "done"]
    assert row["begin"] <= attempt <= dispatch <= done <= row["end"]
    assert type(lag) in (float, int) and isfinite(lag) and 0 <= lag < 30000
    # DOM marker to trusted click is a duration in renderer time. Allow
    # 1 ms at each end for renderer timestamp precision.
    earliest = dispatch - (lag + 2) * 1e6
    latest = done - (lag - 2) * 1e6
    polls = row["polls"]
    assert type(polls) is list and polls
    previous = row["begin"]
    setup = checks = resolution = gap = timers = 0
    next_floor = None
    for i, poll in enumerate(polls):
        start, pre, checked, end = (number(poll[k]) for k in ("start", "pre", "checked", "end"))
        assert previous <= start <= pre <= checked <= end <= row["end"]
        assert number(poll["checks"]) == 1
        if not i:
            setup = start - previous
        else:
            gap += start - previous
            timers += row["used"][min(i - 1, len(row["used"]) - 1)]
            if previous < earliest and latest < start:
                next_floor = (start - latest) / 1e6
        if i + 1 == len(polls):
            assert poll["kind"] == "return" and checked <= attempt <= end
            stop = attempt
        else:
            assert poll["kind"] == "retry" and end <= attempt
            stop = end
        checks += checked - pre
        resolution += pre - start + stop - checked
        previous = end
    seek = attempt - row["begin"]
    assert setup + checks + resolution + gap == seek
    return dict(
        seek=seek / 1e6,
        setup=setup / 1e6,
        checks=checks / 1e6,
        resolution=resolution / 1e6,
        cpu=number(row["cpuUs"]) / 1000,
        gap=gap / 1e6,
        requested=timers,
        polls=len(polls),
        lag=lag,
        next_floor=next_floor,
    )


def load(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def observations(folder, events, mode, scope):
    data = load(folder, "seek.json")
    assert data["mode"] == mode and data["scope"] == scope and data["run"] == folder.name
    results, steps = clicks.receipts(folder, events)
    driver = {r["id"]: r for r in load(folder, "click-driver.json")}
    selected = {}
    for e, call, (cost, marks) in zip(steps, load(folder, "click-host.json"), results, strict=True):
        (key,) = call["ids"]
        assert key not in selected
        selected[key] = (e, driver[key], cost, marks)
    by_seq = {}
    previous = 0
    for row in data["rows"]:
        key = number(row["id"])
        assert key > previous
        previous = key
        e, wire, cost, marks = selected[key]
        seq = e["seq"]
        assert seq not in by_seq
        assert wire["events"][0][1] == number(row["begin"])
        assert wire["events"][-1][1] == number(row["end"])
        assert row["ok"] is (e["status"] == "ok")
        schedule(row, mode)
        by_seq[seq] = (row, wire, cost, marks)
    return by_seq


def summarize(label, rows):
    assert rows
    print(label, len(rows), "samples")
    for field in (
        "seek",
        "setup",
        "checks",
        "resolution",
        "gap",
        "requested",
        "polls",
        "lag",
        "cpu",
        "next_floor",
    ):
        values = sorted(r[field] for r in rows if r[field] is not None)
        if values:
            print(
                field,
                len(values),
                "sum/p50/p95",
                *(
                    round(x, 3)
                    for x in (sum(values), median(values), values[ceil(0.95 * len(values)) - 1])
                ),
            )
        else:
            print(field, 0, "samples")


def field(suite, folder, mode):
    events = list(read_serial_ledger(suite / "runs" / folder.name))
    expected = targets(events, folder.name)
    dom = samples(load(folder, "dashboard-clock.json"), folder.name, expected)
    links = [seq for seq, (_, kind) in expected.items() if kind == 2]
    selected = observations(folder, events, mode, "dashboard")
    assert list(selected) == links and len(links) == 24
    rows = []
    for seq in links:
        row, wire, cost, marks = selected[seq]
        assert marks["input"] == marks["attempt"] == 1 and not marks["retry"]
        item = partition(row, wire, dom[seq][1])
        assert item["seek"] == cost["seek"] / 1e6
        rows.append(item)
    print(folder.name, mode, "first case", expected[links[0]][0])
    summarize("first", rows[:1])
    summarize("later", rows[1:])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    field(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
