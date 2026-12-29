"""Decompose browser request time alongside Python scheduler gaps on the same form."""

import json
import sys
import threading
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

import wire


def measure(path):
    timings = {}
    pulses = []
    session = None
    stop = threading.Event()
    lab = wire.latency.lab
    run = lab.run

    def heartbeat():
        while not stop.wait(0.010):
            pulses.append((perf_counter_ns(), process_time_ns()))

    def received(event):
        if event["type"] != "Fetch":
            return
        response = event["response"]
        case = response["url"].split("/")[-1]
        assert case not in timings and response["status"] == 200
        t = response["timing"]
        assert 0 <= t["sendStart"] <= t["sendEnd"] <= t["receiveHeadersStart"]
        timings[case] = dict(
            send=t["sendEnd"] - t["sendStart"],
            wait=t["receiveHeadersStart"] - t["sendEnd"],
        )

    def observed(engine, *args):
        nonlocal session
        if session is None:
            page = engine.native_page()
            session = page.context.new_cdp_session(page)
            session.on("Network.responseReceived", received)
            session.send("Network.enable")
        return run(engine, *args)

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        with patch.object(lab, "run", observed):
            wire.measure(path, 0)
    finally:
        stop.set()
        thread.join()

    stamps = json.loads((path / "stamps.json").read_text())
    assert stamps.keys() == timings.keys()
    rows = []
    with (path / "sender.jsonl").open("x", encoding="utf-8") as out:
        for r in wire.lines(path / "wire.jsonl"):
            key = f"ok-{r['n']}-{r['i']}-{r['arm']}"
            t = stamps[key]
            block = [(p, c) for p, c in pulses if t["reading"] < p < t["line"]]
            samples = [t["reading"], *(p for p, c in block), t["line"]]
            r.update(
                timings[key],
                pulses=len(block),
                gap=max(b - a for a, b in zip(samples, samples[1:])) / 1e6,
                sampled_cpu=(block[-1][1] - block[0][1]) / 1e6 if block else 0,
            )
            rows.append(r)
            print(json.dumps(r), file=out)
    for slow in (False, True):
        group = [
            r for r in rows if r["i"] >= 0 and r["n"] == 100 and (r["response"] >= 500) == slow
        ]
        if group:
            print(
                "slow",
                slow,
                len(group),
                {
                    k: round(median(r[k] for r in group), 3)
                    for k in ("response", "send", "wait", "pulses", "gap", "sampled_cpu")
                },
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
