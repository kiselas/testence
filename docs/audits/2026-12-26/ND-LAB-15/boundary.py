"""Run the original steady loop with two passive Python protocol timestamps."""

import argparse
import gc
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter_ns as clock
from unittest.mock import patch

from playwright._impl._connection import Connection
from playwright._impl._transport import PipeTransport
from tail import steady

base = Path(__file__).resolve().parents[2] / "2026-12-25"
sys.path.insert(0, str(base / "ND-LAB-12"))
from steady import main as replay  # noqa: E402


def measure(path, n, driver):
    stamps = []
    collections = []
    send = PipeTransport.send
    dispatch = Connection.dispatch

    def start(transport, message):
        if message["method"] == "getAttribute" and message["params"]["name"] == "data-scan":
            stamps.append([message["id"], clock()])
        return send(transport, message)

    def finish(connection, message):
        if stamps and message.get("id") == stamps[-1][0]:
            stamps[-1].append(clock())
        return dispatch(connection, message)

    def collect(phase, info):
        collections.append((clock(), phase, info["generation"]))

    trace = path.with_suffix(".json")
    with ExitStack() as context:
        if driver:
            meter = (base / "ND-LAB-14/meter.cjs").as_posix()
            env = dict(
                LAB_METER=str(trace),
                NODE_OPTIONS=os.getenv("NODE_OPTIONS", "") + f' --require="{meter}"',
            )
            context.enter_context(patch.dict(os.environ, env))
        context.enter_context(patch.object(PipeTransport, "send", start))
        context.enter_context(patch.object(Connection, "dispatch", finish))
        gc.callbacks.append(collect)
        context.callback(gc.callbacks.remove, collect)
        replay(path, n, driver)
    assert len(stamps) == 18 * (n + 4)
    assert all(x[0] < y[0] for x, y in zip(stamps, stamps[1:]))
    if driver:
        assert [x[0] for x in stamps] == [x[0] for x in json.loads(trace.read_text())]
    (path / "protocol.json").write_text(json.dumps(dict(stamps=stamps, gc=collections)))
    active = iter(stamps)
    with (path / "phases.jsonl").open("x", encoding="utf-8") as out:
        slow = 0
        longest = {}
        for idx, row in enumerate(steady(path, n, driver, trace if driver else None)):
            if idx % (n * 2) == 0:
                for _ in range(8):
                    next(active)
            rid, t0, t1 = next(active)
            protocol = (t1 - t0) / 1e6
            assert row.get("id", rid) == rid and 0 <= protocol <= row["wall"]
            row.update(id=rid, python=row["wall"] - protocol, protocol=protocol)
            if driver:
                row["pipe"] = protocol - row["node"] - row["browser"]
                assert row["pipe"] >= 0
            print(json.dumps(row), file=out)
            if row["wall"] > longest.get("wall", 0):
                longest = row
            if row["wall"] > 100:
                slow += 1
                print("slow", row, [event for event in collections if t0 <= event[0] <= t1])
        print(idx + 1, slow, longest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--driver", action="store_true")
    parser.add_argument("--pairs", type=int, default=540)
    opts = parser.parse_args()
    measure(opts.out.resolve(), opts.pairs, opts.driver)
