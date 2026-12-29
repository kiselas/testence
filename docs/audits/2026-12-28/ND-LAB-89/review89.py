"""Validate every proof and bracket a DOM change with independent clock domains."""

import json
import math
import sys
from pathlib import Path
from statistics import median
from unittest.mock import patch

import series89 as lab

sys.path.insert(0, str(lab.HERE.parent / "ND-LAB-86"))
import contexts86  # noqa: E402
import review83 as old  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def union(intervals):
    total = 0
    last = -math.inf
    for start, end in sorted(intervals):
        if start < end:
            total += max(0, end - max(start, last))
            last = max(last, end)
    return total


def spans(calls, key):
    return [(e["begin"], min(e.get("end", c["end"]), c["end"])) for c in calls for e in c[key]]


def driver(sample, calls, low, high, mark):
    native = sample["calls"]
    assert native and len(native) == len(calls)
    wire = sample["wire"]
    ids = [c["id"] for c in wire]
    assert ids == sorted(set(ids))
    for n, w, c in zip(native, wire, calls, strict=True):
        assert c["id"] == w["id"] and c["strict"] is True
        assert n["begin"] <= w["send"] <= w["receive"] <= n["end"]
        assert w["timeout"] == n["window"]
        assert c["error"] == (n["error"] is not None)
        assert n["window"] == c["timeout"]
    # Bound Node's offset with both Python edges of each command. A CDP
    # exchange can outlive a timeout. Clip such spans to their host command.
    lower = max(n["send"] - c["start"] for n, c in zip(wire, calls, strict=True)) - 1
    upper = min(n["receive"] - c["end"] for n, c in zip(wire, calls, strict=True)) + 1
    assert lower <= upper
    duration = sum(c["end"] - c["start"] for c in calls)
    external = sum(n["end"] - n["begin"] for n in native) - duration
    pipe = sum(w["receive"] - w["send"] for w in wire) - duration
    timers = spans(calls, "timers")
    cdp = spans(calls, "calls")
    assert cdp
    assert all(t["requested"] <= c["timeout"] / 5 for c in calls for t in c["timers"])
    if duration > 45 and len(cdp) >= 5 and not timers:
        print("inspect timer", ids, duration, len(cdp))
    # Hold the driver offset constant for the entire check.
    earliest = mark["before"] + low - upper
    latest = mark["closed"] + high - lower

    def remaining(rows, edge):
        return union((max(start, edge), end) for start, end in rows)

    return dict(
        driver=duration,
        external=external,
        pipe=pipe,
        host=external - pipe,
        driver_cpu=sum(c["cpu"] for c in calls),
        cdp=union(cdp),
        timer=union(timers),
        residual=duration - union(cdp + timers),
        exchanges=len(cdp),
        pauses=len(timers),
        post_timer_min=remaining(timers, latest),
        post_timer_max=remaining(timers, earliest),
        post_cdp_min=remaining(cdp, latest),
        post_cdp_max=remaining(cdp, earliest),
        driver_error=(upper - lower) / 2,
    )


def measured(dest, case, index, group, worker):
    sample = read(dest / f"sample-{case}.json")
    calls = sample["calls"]
    mark = sample["marks"]
    times = sample["times"]
    low = max(b[0] for b in sample["bounds"])
    high = min(b[1] for b in sample["bounds"])
    assert low <= high
    assert calls and calls[-1]["error"] is None
    assert all(c["error"] == "TimeoutError" for c in calls[:-1])
    assert times["begin"] <= calls[0]["begin"] <= calls[-1]["end"] <= times["end"]
    assert (
        mark["open"]
        and mark["click"] <= mark["response"] <= mark["before"] <= mark["closed"] <= mark["text"]
    )
    assert mark["reason"] == ("removed" if (index + lab.CASES.index(case)) % 2 else "closed")
    result = dict(
        delay=lab.condition(group, index, case)[0],
        click_until_closed=mark["closed"] - mark["click"],
        click_until_fetch_reply=mark["response"] - mark["click"],
        calls=len(calls),
        native=sum(c["end"] - c["begin"] for c in calls),
        since_begin_min=mark["before"] + low - calls[0]["begin"],
        since_begin_max=mark["closed"] + high - calls[0]["begin"],
        lag_min=calls[-1]["end"] - mark["closed"] - high,
        lag_max=calls[-1]["end"] - mark["before"] - low,
        error=(high - low) / 2,
    )
    assert result["lag_max"] >= 0
    if "durations" in times:
        result.update(times["durations"])
    path = dest / f"{worker}.json"
    if path.exists():
        result.update(driver(sample, read(path), low, high, mark))
    return result


def inspect(dest, group, index):
    cases = lab.CASES
    original = old.bench.form_html
    source = lab.test_source(old.bench).replace("VARIANTS", repr(list(cases)))
    assert (dest / "test_save.py").read_text(encoding="utf-8") == source
    with patch.object(old.bench, "form_html", lambda v: lab.page(original, group, index, v)):
        stamp, timing, costs = old.inspect(dest, "valid", True)
    assert len(costs) == 4
    contexts86.check(dest)
    path = dest / "runs" / f"fresh-{dest.name}"
    records = []
    for i in range(4):
        worker = f"gw{i}"
        events = [
            json.loads(line)
            for line in (path / f"run-{worker}.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        (header,) = [e for e in events if e["kind"] == "test.start"]
        case = header["test"].split("[")[-1][:-1]
        steps = [e for e in events if e["kind"] == "step.start"]
        ends = [e for e in events if e["kind"] == "step.end"]
        assert [e["step"] for e in steps] == [e["step"] for e in ends] == ["s1", "s2", "s3", "s4"]
        assert all(e["weakenings"] == [] for e in steps)
        assert all(e["status"] == "ok" and e["children"] == 0 for e in ends)
        assert steps[2]["target"] == f"css={lab.SELECTOR!r}"
        assert ends[3]["operation"]["method"] == "expect_text"
        assert ends[3]["operation"]["dispatch"] == "returned"
        (write,) = [e for e in events if e["kind"] == "persistence.write"]
        (visible,) = [e for e in events if e.get("assertion_id") == "a.visible"]
        (stored,) = [e for e in events if e.get("assertion_id") == "a.stored"]
        assert write["step"] == "s2" and write["status"] == 201
        assert stored["persistence"]["write_id"] == write["event_id"] and visible["step"] == "s4"
        assert all(e["method"] == "GET" for e in events if e["kind"] == "api.request")
        data = dict(
            case=case,
            click=ends[1]["duration_ms"],
            hidden=ends[2]["duration_ms"],
            text=ends[3]["duration_ms"],
        )
        if (dest / f"sample-{case}.json").exists():
            data.update(measured(dest, case, index, group, worker))
        records.append(data)
    return stamp, timing, sorted(records, key=lambda r: r["case"])


def report(root, name, group, count, watch):
    rows = [[], []]
    wall = [[], []]
    stamp = None
    for index in range(count):
        clocks = []
        for k, arm in enumerate(lab.ARMS):
            dest = root / name / f"p{index}-{arm}"
            data, timing, samples = inspect(dest, group, index)
            if stamp is None:
                stamp = data
            assert data == stamp
            clocks.append(timing)
            for record in samples:
                assert ("driver" in record) == (
                    watch == "driver" or (watch == "overhead" and k == 1)
                )
                assert ("calls" in record) == (
                    watch != "plain" and not (watch == "overhead" and k == 0)
                )
                assert ("TaskDuration" in record) == (watch == "renderer")
            rows[k].extend(samples)
            wall[k].append(read(dest / "external.json"))
        assert set(old.run.compare(*clocks)["workload"]["differences"]) <= {"polling"}
    assert [r["case"] for r in rows[0]] == [r["case"] for r in rows[1]]
    for i, side in enumerate(rows):
        for key in side[0]:
            if key == "case":
                continue
            values = [s[key] for s in side]
            print(
                lab.ARMS[i],
                key,
                len(values),
                *[
                    round(v, 3)
                    for v in (
                        min(values),
                        median(values),
                        sorted(values)[math.ceil(len(values) * 0.95) - 1],
                        max(values),
                        sum(values),
                    )
                ],
            )
    for key in ("hidden", "wall"):
        a, b = wall if key == "wall" else [[r[key] for r in side] for side in rows]
        d = [y - x for x, y in zip(a, b, strict=True)]
        print(
            key,
            "paired",
            round(median(d), 3),
            sum(x < 0 for x in d),
            "/",
            len(d),
            [round(x, 3) for x in d] if key == "wall" else "",
        )
    with (root / name / "report.json").open("x") as handle:
        json.dump(dict(rows=rows, wall=wall), handle)


if __name__ == "__main__":
    assert __debug__
    report(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
