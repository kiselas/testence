"""Cross-check previous CDP lengths offline using the same stdlib HTTP/1.0 header sizes."""

import io
import json
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from integrity import sources


def size(body, kind, number):
    handler = BaseHTTPRequestHandler.__new__(BaseHTTPRequestHandler)
    handler.request_version = "HTTP/1.1"
    handler.wfile = io.BytesIO()
    handler.log_request = lambda *args: None
    handler.send_response(200)
    handler.send_header("Content-Type", kind)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("X-Lab-Id", str(number))
    handler.end_headers()
    return len(body) + handler.wfile.tell()


def inspect(root):
    pages = sources(root / "nav")
    counters = {k: Counter() for k in pages}
    for group in ("nav", "orders"):
        data = json.loads((root / group / "phases.json").read_bytes())
        groups = data["groups"] if group == "nav" else data
        assert len(groups) == 8
        for label, rows in groups.items():
            assert len(rows) == (24 if group == "nav" else 12)
            for row in rows:
                key = "/form" if group == "orders" else row["path"].split("?")[0] + "?i=0"
                body, _, _, kind = pages[key]
                expected = size(body, kind, row["id"])
                counters[key][row["bytes"] - expected] += 1
    assert all(c.total() == 96 for c in counters.values())
    for key, c in counters.items():
        print(key, "extra bytes -> count", dict(c))
    return all(set(c) == {0} for c in counters.values())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if not inspect(Path(sys.argv[1])):
        raise SystemExit(2)
