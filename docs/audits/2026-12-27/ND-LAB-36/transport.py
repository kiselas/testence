"""Interleave synthetic document response policies without changing a UI action."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-35"))
import witness  # noqa: E402

capture = witness.controls.capture
clock = capture.clock
lab = witness.controls.cycle.form


def measure(root, policy, size, reverse, document=None):
    assert policy in ("pair", "close", "pad", "html", "base")
    assert (document is not None) == (policy == "html")
    directory = root / policy
    path = directory / f"aa{size}-{reverse}Wire"
    render = lab.form

    def markup(*args):
        data = render(*args)
        if policy != "pad":
            return data
        # Both documents receive exactly the same code. Only trailing JSON
        # whitespace changes, with assignment fixed before any server read.
        key = b"body:JSON.stringify(Object.fromEntries(new FormData(form)))"
        assert data.count(key) == 1
        tail = f'+ " ".repeat((Number(location.pathname.slice(-1)) ^ {reverse}) * 1560)'
        return data.replace(key, key + tail.encode())

    records = []
    connections = {}

    class Server(lab.LoopbackHTTPServer):
        def get_request(self):
            begin = clock()
            sock, addr = super().get_request()
            connections[sock] = (len(connections) + 1, begin, clock())
            return sock, addr

        def __init__(self, address, handler):
            class Observer(handler):
                def setup(self):
                    self.setup_at = clock()
                    self.request_number = 0
                    super().setup()

                def handle_one_request(self):
                    self.request_number += 1
                    self.read_at = clock()
                    self.protocol_version = "HTTP/1.1"
                    return super().handle_one_request()

                def parse_request(self):
                    line = clock()
                    if not super().parse_request():
                        return False
                    edit = self.path.startswith("/edit/")
                    self.finish_pair = False
                    if not edit and not self.path.startswith("/read/"):
                        self.close_connection = True
                        self.protocol_version = "HTTP/1.0"
                        return True
                    name = self.path[6:]
                    variant = int(name[-1]) ^ reverse
                    modern = edit and policy in ("pair", "close") and (variant or policy == "close")
                    self.protocol_version = "HTTP/1.1" if modern else "HTTP/1.0"
                    persistent = modern and variant == 1 and self.command == "GET"
                    if persistent:
                        assert self.request_version == "HTTP/1.1" and not self.close_connection
                    else:
                        self.close_connection = True
                        self.finish_pair = bool(modern)
                    serial, begin, accepted = connections[self.request]
                    self.event = dict(
                        name=name,
                        kind="post" if self.command == "POST" else "doc" if edit else "read",
                        verb=self.command,
                        variant=variant,
                        protocol=self.protocol_version,
                        connection=serial,
                        number=self.request_number,
                        begin=begin,
                        accepted=accepted,
                        setup=self.setup_at,
                        read=self.read_at,
                        line=line,
                        parsed=clock(),
                        length=int(self.headers.get("Content-Length", 0)),
                    )
                    records.append(self.event)
                    return True

                def do_POST(self):  # noqa: N802
                    if policy == "pair":
                        return super().do_POST()
                    stream, event = self.rfile, self.event

                    class Body:
                        def read(self, n):
                            assert "body_begin" not in event and n == event["length"]
                            event["body_begin"] = clock()
                            data = stream.read(n)
                            event["body_end"] = clock()
                            assert len(data) == n
                            if policy == "pad":
                                bare = data.rstrip(b" ")
                                event["padding"] = len(data) - len(bare)
                                assert (
                                    bare.endswith(b"}")
                                    and event["padding"] == 1560 * event["variant"]
                                )
                            return data

                    self.rfile = Body()
                    try:
                        return super().do_POST()
                    finally:
                        self.rfile = stream

                def respond(self, payload, kind="application/json"):
                    if document is not None and kind == "text/html; charset=utf-8":
                        payload = document(payload, self.event)
                    if policy != "pair" and self.command == "POST":
                        self.event["response"] = clock()
                    return super().respond(payload, kind)

                def end_headers(self):
                    if getattr(self, "finish_pair", False):
                        self.send_header("Connection", "close")
                    super().end_headers()

            super().__init__(address, Observer)

    opts = os.getenv("NODE_OPTIONS", "") + f' --require="{(HERE / "network.cjs").as_posix()}"'
    with (
        patch.object(lab, "LoopbackHTTPServer", Server),
        patch.object(lab, "form", markup),
        patch.dict(os.environ, {"NODE_OPTIONS": opts, "LAB36_NET": str(path / "network.json")}),
    ):
        witness.measure(directory, "aa", size, reverse)
    with (path / "server.json").open("x", encoding="utf-8") as file:
        json.dump(records, file)
    print(
        policy,
        size,
        reverse,
        "server",
        len(records),
        "connections",
        len(connections),
        "CDP",
        len(witness.phases.read(path / "network.json")),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, policy, size, reverse = sys.argv[1:]
    assert policy in ("pair", "close", "pad") and size in ("2", "100") and reverse in ("0", "1")
    assert policy != "pad" or size == "2"
    measure(Path(root).resolve(), policy, int(size), int(reverse))
