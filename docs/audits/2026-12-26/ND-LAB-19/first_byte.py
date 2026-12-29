"""Separate the first readable byte from the rest of the POST request line."""

import json
import socket
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-17"))
import sender  # noqa: E402


def measure(path):
    stamps = {}
    handle = BaseHTTPRequestHandler.handle_one_request
    parse = BaseHTTPRequestHandler.parse_request

    def peek(handler):
        start = perf_counter_ns()
        first = handler.connection.recv(1, socket.MSG_PEEK)
        handler.peek = start, perf_counter_ns(), first
        handle(handler)

    def verify(handler):
        valid = parse(handler)
        if valid and handler.command == "POST":
            start, end, first = handler.peek
            case = handler.path[6:]
            assert (
                case not in stamps
                and first == b"P"
                and handler.raw_requestline.startswith(b"POST ")
            )
            stamps[case] = start, end
        return valid

    with (
        patch.object(BaseHTTPRequestHandler, "handle_one_request", peek),
        patch.object(BaseHTTPRequestHandler, "parse_request", verify),
    ):
        sender.measure(path)

    server = json.loads((path / "stamps.json").read_text())
    assert server.keys() == stamps.keys()
    rows = sender.wire.lines(path / "sender.jsonl")
    with (path / "first.jsonl").open("x", encoding="utf-8") as out:
        for r in rows:
            case = f"ok-{r['n']}-{r['i']}-{r['arm']}"
            t = server[case]
            start, end = stamps[case]
            assert t["reading"] <= start <= end <= t["line"]
            r.update(
                before=(start - t["reading"]) / 1e6,
                peek=(end - start) / 1e6,
                rest=(t["line"] - end) / 1e6,
            )
            print(json.dumps(r), file=out)
    for n in (2, 100):
        for slow in (False, True):
            subset = [
                r for r in rows if r["n"] == n and r["i"] >= 0 and (r["response"] >= 500) == slow
            ]
            if subset:
                print(
                    n,
                    slow,
                    len(subset),
                    {
                        k: round(median(r[k] for r in subset), 3)
                        for k in ("before", "peek", "rest", "response", "cycle")
                    },
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
