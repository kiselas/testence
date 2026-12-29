"""Compare HTTP/1.1 with and without explicit close, on the unmodified form."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from ownership import first_byte, lab, wire


def measure(path, close):
    history = []

    class Server(lab.LoopbackHTTPServer):
        def __init__(self, address, handler):
            class Protocol(handler):
                protocol_version = "HTTP/1.1"

                def end_headers(self):
                    if close:
                        self.send_header("Connection", "close")
                    super().end_headers()

                def parse_request(self):
                    valid = super().parse_request()
                    if valid:
                        history.append(
                            dict(
                                connection=self.accepted,
                                method=self.command,
                                path=self.path,
                                version=self.request_version,
                            )
                        )
                    return valid

            super().__init__(address, Protocol)

    with patch.object(lab, "LoopbackHTTPServer", Server):
        first_byte.measure(path)

    (path / "connections.json").write_text(json.dumps(history), encoding="utf-8")
    reconcile(path, close)


def reconcile(path, close):
    history = json.loads((path / "connections.json").read_text(encoding="utf-8"))
    rows = wire.lines(path / "first.jsonl")
    stamps = json.loads((path / "stamps.json").read_text(encoding="utf-8"))
    seen = set()
    posts = {}
    for h in history:
        connection = h["connection"]
        if close:
            assert connection not in seen
        if h["method"] == "POST":
            assert h["path"].startswith("/edit/") and h["version"] == "HTTP/1.1"
            case = h["path"][6:]
            assert case not in posts and stamps[case]["accepted"] == connection
            posts[case] = connection in seen
        seen.add(connection)
    assert len(rows) == len(posts) == 52 and posts.keys() == stamps.keys()
    print(
        path.name,
        "new POST connections including warmup",
        [k for k, v in posts.items() if not v][:2],
        "count",
        sum(not v for v in posts.values()),
    )
    print(path.name, "distinct POST connections", len({s["accepted"] for s in stamps.values()}))
    for n in (2, 100):
        batch = [r for r in rows if r["n"] == n and r["i"] >= 0]
        used = [r for r in batch if posts[f"ok-{n}-{r['i']}-{r['arm']}"]]
        assert len(used) == (0 if close else 24)
        print(
            path.name,
            n,
            "reused",
            len(used),
            "slow on reused",
            sum(r["response"] >= 500 for r in used),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sys.argv[2] in ("close", "keep")
    measure(Path(sys.argv[1]).resolve(), sys.argv[2] == "close")
