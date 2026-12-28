"""Private Playwright 1.62 experiment. The menu observer is not a test oracle."""

import json
import sys
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Marker:
    """Conditional bounds in driver nanoseconds. Never compare clock origins."""

    begin: int
    attempt: int
    dispatch: int
    earliest: int
    latest: int
    retries: tuple[tuple[int, int], ...]

    def overlap(self, start: int, stop: int) -> tuple[int, int]:
        """Time in [start, stop] after the marker, clipped to that interval."""
        assert self.begin <= start <= stop <= self.dispatch
        return max(0, stop - max(start, self.latest)), max(0, stop - max(start, self.earliest))

    def retry_overlap(self) -> tuple[int, int]:
        """Only retry-to-check gaps after the first pointer attempt."""
        low = high = 0
        for start, stop in self.retries:
            a, b = self.overlap(start, stop)
            low += a
            high += b
        return low, high


def marker(driver, lag) -> Marker:
    """Bracket one trusted click inside its input call, allowing 1 ms per DOM timestamp."""
    assert driver["safe"] is True and number(driver["id"]) > 0
    events = driver["events"]
    assert events and events[0][0] == "begin" and events[-1][0] == "end"
    previous = None
    last = 0
    marks: dict[str, int] = {}
    retries = []
    for kind, ns in events:
        assert number(ns) >= last and ns > 0
        if previous is not None:
            assert previous in clicks.NEXT and kind in clicks.NEXT[previous]
            if previous == "retry":
                retries.append((last, ns))
        if kind in ("begin", "attempt", "input", "done"):
            assert kind not in marks
            marks[kind] = ns
        previous, last = kind, ns
    assert set(marks) == {"begin", "attempt", "input", "done"}
    assert type(lag) in (float, int) and 0 <= lag < 30000 and isfinite(lag)
    # Round the duration outwards before subtracting it from a large integer clock.
    numerator, denominator = lag.as_integer_ratio()
    low, rest = divmod(numerator * 1_000_000, denominator)
    high = low + int(bool(rest))
    return Marker(
        marks["begin"],
        marks["attempt"],
        marks["input"],
        marks["input"] - high - 2_000_000,
        marks["done"] - low + 2_000_000,
        tuple(retries),
    )


def lookup_interval(poll, checked, stop, expected):
    lookups = poll["lookups"]
    assert type(lookups) is list and len(lookups) == 1
    lookup = lookups[0]
    assert set(lookup) == {"start", "end", "exact", "kind"} and lookup["exact"] is True
    left, right = number(lookup["start"]), number(lookup["end"])
    assert checked <= left <= right <= stop and lookup["kind"] == expected
    return left, right


def late_duplicate(row):
    """The fixture separately requires Playwright's strict violation and zero input."""
    polls = row["polls"]
    assert row["ok"] is False and "attempt" not in row
    assert type(polls) is list and len(polls) >= 2
    previous = number(row["begin"])
    for i, poll in enumerate(polls):
        start, pre, checked, end = (number(poll[k]) for k in ("start", "pre", "checked", "end"))
        assert previous <= start <= pre <= checked <= end <= number(row["end"])
        assert number(poll["checks"]) == 1
        last = i == len(polls) - 1
        assert poll["kind"] == ("error" if last else "retry")
        lookup_interval(poll, checked, end, "error" if last else "empty")
        previous = end


def partition(row, driver, lag):
    """Split only the interval ending at the first pointer attempt."""
    assert row["ok"] is True and driver["safe"] is True
    events = driver["events"]
    assert number(row["id"]) == number(driver["id"]) > 0
    assert events[0] == ["begin", number(row["begin"])] and events[-1] == [
        "end",
        number(row["end"]),
    ]
    window = marker(driver, lag)
    attempt = window.attempt
    assert number(row["attempt"]) == attempt
    after_low, after_high = window.overlap(window.begin, attempt)
    retry_low, retry_high = window.retry_overlap()
    gap_low = gap_high = 0
    polls = row["polls"]
    assert type(polls) is list and polls
    previous = row["begin"]
    setup = checks = resolution = gap = timers = 0
    empty = handle = handoff = 0
    lookup_low = lookup_high = 0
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
            lower, upper = window.overlap(previous, start)
            gap_low += lower
            gap_high += upper
            if previous < window.earliest and window.latest < start:
                next_floor = lower / 1e6
        # A miss returns null before the result metadata / element reads.
        # Reject detached or ambiguous histories rather than counting a
        # resolved handle on an earlier poll as an ordinary miss.
        if i + 1 == len(polls):
            assert poll["kind"] == "return" and checked <= attempt <= end
            stop = attempt
            left, right = lookup_interval(poll, checked, stop, "handle")
            handle = right - left
            handoff = attempt - right
        else:
            assert poll["kind"] == "retry" and end <= attempt
            stop = end
            left, right = lookup_interval(poll, checked, stop, "empty")
            empty += right - left
        lower, upper = window.overlap(left, right)
        lookup_low += lower
        lookup_high += upper
        checks += checked - pre
        resolution += pre - start + stop - checked
        previous = end
    seek = attempt - row["begin"]
    assert setup + checks + resolution + gap == seek
    assert 0 <= gap_low <= gap_high <= gap and gap_low <= after_low and gap_high <= after_high
    overhead = resolution - empty - handle - handoff
    assert overhead >= 0 and 0 <= lookup_low <= lookup_high <= empty + handle
    assert lookup_low + gap_low <= after_low and lookup_high + gap_high <= after_high
    return dict(
        seek=seek / 1e6,
        setup=setup / 1e6,
        checks=checks / 1e6,
        resolution=resolution / 1e6,
        empty_lookups=empty / 1e6,
        handle_lookup=handle / 1e6,
        handoff=handoff / 1e6,
        callback_rest=overhead / 1e6,
        lookup_after_min=lookup_low / 1e6,
        lookup_after_max=lookup_high / 1e6,
        cpu=number(row["cpuUs"]) / 1000,
        gap=gap / 1e6,
        requested=timers,
        polls=len(polls),
        lag=lag,
        next_floor=next_floor,
        after_marker_min=after_low / 1e6,
        after_marker_max=after_high / 1e6,
        gap_after_min=gap_low / 1e6,
        gap_after_max=gap_high / 1e6,
        retry_after_min=retry_low / 1e6,
        retry_after_max=retry_high / 1e6,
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
        "empty_lookups",
        "handle_lookup",
        "handoff",
        "callback_rest",
        "lookup_after_min",
        "lookup_after_max",
        "gap",
        "requested",
        "polls",
        "lag",
        "cpu",
        "next_floor",
        "after_marker_min",
        "after_marker_max",
        "gap_after_min",
        "gap_after_max",
        "retry_after_min",
        "retry_after_max",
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
