"""Bound the CDP clock offset on each side of a measured browser save."""

import json
import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

from ownership import first_byte, lab, wire


def clock(session):
    start = perf_counter_ns()
    metrics = session.send("Performance.getMetrics")["metrics"]
    end = perf_counter_ns()
    (stamp,) = (m["value"] for m in metrics if m["name"] == "Timestamp")
    return start, stamp, end


def measure(path):
    session = None
    run = lab.run
    marks = {}
    records = {}

    def on_response(event):
        if event["type"] != "Fetch":
            return
        response = event["response"]
        case = response["url"].split("/")[-1]
        assert case not in records and response["status"] == 200
        records[case] = response["timing"]

    def observed(engine, writer, store, cases, url, n, i, arm):
        nonlocal session
        if session is None:
            page = engine.native_page()
            session = page.context.new_cdp_session(page)
            session.on("Network.responseReceived", on_response)
            session.send("Network.enable")
            session.send("Performance.enable")
        key = f"ok-{n}-{i}-{arm}"
        start = clock(session)
        row = run(engine, writer, store, cases, url, n, i, arm)
        end = clock(session)
        assert key not in marks
        marks[key] = (start, end)
        return row

    with patch.object(lab, "run", observed):
        first_byte.measure(path)
    (path / "clocks.json").write_text(json.dumps([marks, records]), encoding="utf-8")
    reconcile(path)


def interval(mark):
    start, stamp, end = mark
    # Cover rounding of CDP microseconds. A timestamp sampled during the call
    # must fall between Python's request and return on a stable clock.
    return start / 1e6 - stamp * 1000 - 0.001, end / 1e6 - stamp * 1000 + 0.001


def reconcile(path):
    marks, records = json.loads((path / "clocks.json").read_text(encoding="utf-8"))
    stamps = json.loads((path / "stamps.json").read_text(encoding="utf-8"))
    assert marks.keys() == records.keys() == stamps.keys() and len(marks) == 52
    result = []
    for row in wire.lines(path / "first.jsonl"):
        key = f"ok-{row['n']}-{row['i']}-{row['arm']}"
        before, after = marks[key]
        t, local = records[key], stamps[key]
        assert before[2] <= local["click"] <= local["sent"] <= after[0]
        bounds = [interval(m) for m in (before, after)]
        assert max(b[0] for b in bounds) <= min(b[1] for b in bounds), (key, bounds)
        # Keep the wider of the two outer limits rather than selecting one midpoint.
        lo, hi = min(b[0] for b in bounds), max(b[1] for b in bounds)
        sent = 1000 * t["requestTime"] + t["sendEnd"]
        headers = 1000 * t["requestTime"] + t["receiveHeadersStart"]
        assert before[1] * 1000 <= sent <= headers <= after[1] * 1000
        assert abs(headers - sent - row["wait"]) < 0.01
        first = local["line"] / 1e6 - row["rest"]
        last = local["sent"] / 1e6
        inbound = [first - sent - hi, first - sent - lo]
        outbound = [headers + lo - last, headers + hi - last]
        assert first <= last and inbound[1] >= 0 and outbound[1] >= 0
        assert abs(inbound[0] + last - first + outbound[1] - row["wait"]) < 0.01
        r = dict(case=key, width=hi - lo, inbound=inbound, server=last - first, outbound=outbound)
        result.append(r)
        if row["response"] >= 500:
            print(key, "in/server/out", [round(x, 2) for x in (*inbound, last - first, *outbound)])
    assert len(result) == 52
    print("max offset range ms", round(max(r["width"] for r in result), 3))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
