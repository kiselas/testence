"""Preserve Python/driver timing on both passing and failing reads."""

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

from cost import CSS, MODES, PAIRS, READS, SIZES, main
from playwright._impl._connection import Connection
from playwright._impl._transport import PipeTransport


def profile(root, label):
    meter = Path(__file__).resolve().parent.parent / "ND-LAB-44/meter.cjs"
    os.environ["NODE_OPTIONS"] = (
        os.environ.get("NODE_OPTIONS", "") + f' --require="{meter.as_posix()}"'
    )
    os.environ["LAB44_NODE"] = str(root / (label + "-node.json"))
    send = PipeTransport.send
    dispatch = Connection.dispatch
    pending = {}
    calls = []
    malformed = []

    def begin(transport, message):
        if message["method"] == "getAttribute":
            key = message["id"]
            params = message["params"]
            if (
                key in pending
                or params.get("name") != "data-scan"
                or message["metadata"].get("timeout") != 500
            ):
                malformed.append(key)
            mode = "capture" if "testence_scan=capture" in params["selector"] else "scan"
            if (mode == "scan") != ("testence_scan=start" in params["selector"]):
                malformed.append(key)
            row = [key, mode, time.perf_counter_ns() / 1e6]
            pending[key] = row
            calls.append(row)
        return send(transport, message)

    def finish(connection, message):
        if message.get("id") in pending:
            row = pending.pop(message["id"])
            row.extend([time.perf_counter_ns() / 1e6, "error" in message])
        return dispatch(connection, message)

    try:
        with (
            patch.object(PipeTransport, "send", begin),
            patch.object(Connection, "dispatch", finish),
        ):
            main(root, label)
    finally:
        with (root / (label + "-python.json")).open("x") as out:
            json.dump(dict(calls=calls, malformed=malformed), out)


def check(root, label):
    node = json.loads((root / (label + "-node.json")).read_bytes())
    data = json.loads((root / (label + "-python.json")).read_bytes())
    assert not data["malformed"]
    py = data["calls"]
    faults = json.loads((root / (label + "-faults.json")).read_bytes())
    rows = [json.loads(line) for line in (root / (label + ".jsonl")).read_text().splitlines()]
    names = [
        (r["size"], r["i"], r["css"], mode, j)
        for r in rows
        for mode in r["arms"]
        for j in range(READS + 1)
    ]
    batches = {
        (r["size"], r["i"], r["css"], mode): metric
        for r in rows
        for mode, metric in r["arms"].items()
    }
    assert set(batches) == {
        (size, i, css, mode)
        for size in SIZES
        for i in range(PAIRS)
        for css in CSS
        for mode in MODES
    }
    remote = [r for r in node["calls"] if r[1] == "getAttribute"]
    assert len(remote) == PAIRS * 2 * 3 * 2 * (READS + 1)
    samples = []
    for (key, mode, a, b, error), (rid, _, start, stop), name in zip(
        py, remote, names, strict=True
    ):
        assert key == rid and name[3] == mode and a <= b and start <= stop
        samples.append((b - a, stop - start, error, name, key, start, stop))
    assert max(
        a - start for (_, _, a, _, _), (_, _, start, _) in zip(py, remote, strict=True)
    ) <= min(b - stop for (_, _, _, b, _), (_, _, _, stop) in zip(py, remote, strict=True))
    print(
        label,
        len(samples),
        "read errors",
        sum(s[2] for s in samples),
        "faults",
        len(faults),
        "at least 100ms",
        sum(s[0] >= 100 for s in samples),
    )
    longest = max(s[0] for s in samples)
    for wire, rpc, error, name, key, start, stop in samples:
        if wire >= 100 or error or wire == longest:
            commands = [
                (r[1], r[4], round(r[2] - start, 3), round(r[3] - start, 3) if r[3] else None, r[5])
                for r in node["cdp"]
                if start <= r[2] < stop
            ]
            print(key, name, error, round(wire, 3), round(rpc, 3), round(wire - rpc, 3), commands)
            if name[-1] > 0:
                batch = batches[name[:-1]]
                print(
                    "batch of",
                    READS,
                    "wall, task",
                    round(batch["wall"] * READS, 3),
                    round(batch["task"] * READS, 3),
                )
    assert not faults and not any(s[2] for s in samples)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    for name in sys.argv[2:]:
        if (folder / (name + "-python.json")).exists():
            check(folder, name)
        else:
            try:
                profile(folder, name)
            finally:
                if (folder / (name + "-faults.json")).exists():
                    check(folder, name)
