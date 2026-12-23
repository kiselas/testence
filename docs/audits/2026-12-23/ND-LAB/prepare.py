"""Synthetic loopback preparation. Run from the repository root, one process at a time."""

import argparse
import json
import socket
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from testence import readiness

PLAN = {
    "schema": "testence/planspec/2",
    "project_id": "lab",
    "id": "lab.plan",
    "title": "Local",
    "claims": [{"id": "lab.saved", "statement": "Saved", "oracles": ["ui", "api"]}],
    "assertions": [{"id": "lab.read", "claim_id": "lab.saved", "oracle": "api"}],
    "scenarios": [
        {
            "id": "lab.case",
            "title": "Prepare",
            "claims": ["lab.saved"],
            "capabilities": ["browser.dom"],
        }
    ],
}


def run(root, mode, workers, cap):
    hits, attempts = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            if mode == "hang" and self.path in ("/h5", "/h6"):
                time.sleep(5.5)
                return
            if mode == "slow" and self.path in ("/h5", "/h6"):
                time.sleep(1.2)
            self.send_response(503 if mode == "mixed" and self.path == "/h6" else 200)
            self.end_headers()
            self.wfile.write(
                b'{"ready":false}' if mode == "mixed" and self.path == "/h7" else b'{"ready":true}'
            )

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler, bind_and_activate=False) as server:
        server.server_bind()
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})

        def listen():
            server.server_activate()
            thread.start()

        if mode not in ("down", "recover"):
            listen()
        checks = []
        first = 0
        for group, n in enumerate((5, 12, 2, 7)):
            for i in range(first, first + n):
                http = {
                    "id": f"h{i}",
                    "type": "http",
                    "path": f"/h{i}",
                    "timeout_ms": 5000,
                    "json_pointer": "/ready",
                    "equals": True,
                }
                if cap:
                    http["connect_timeout_ms"] = cap
                checks.append(http)
            first += n
            if group < 3:
                for j in range((3, 4, 3)[group]):
                    checks.append(
                        {"id": f"env{group}-{j}", "type": "env", "variables": ["ND_LAB_MISSING"]}
                    )
        ids = [c["id"] for c in checks]
        (root / "testence.json").write_text(
            json.dumps(
                {
                    "project_id": "lab",
                    "base_url": base,
                    "readiness": {
                        "schema": "testence/readiness/1",
                        "oracle_adapters": ["api"],
                        "checks": checks,
                        "scenarios": {"lab.case": ids},
                    },
                }
            ),
            encoding="utf-8",
        )
        original = readiness._run_check

        def observe(check, **kwargs):
            result = original(check, **kwargs)
            if mode == "recover" and check["id"] == "env0-0":
                listen()
            return result

        connect = socket.socket.connect

        def record(sock, address):
            assert address == server.server_address
            attempts.append(sock.gettimeout())
            return connect(sock, address)

        try:
            with (
                patch.object(readiness, "_run_check", observe),
                patch.object(socket.socket, "connect", record),
            ):
                report = readiness.prepare_plan(root / "plan.json", root, http_workers=workers)
        finally:
            if thread.ident:
                server.shutdown()
                thread.join()
    unavailable = {"down": 26, "recover": 5}.get(mode, 0)
    assert Counter(hits) == Counter(f"/h{i}" for i in range(unavailable, 26)), hits
    assert len(attempts) == 26, attempts
    bad = {f"h{i}" for i in range(unavailable)}
    bad.update({"hang": ["h5", "h6"], "mixed": ["h6", "h7"]}.get(mode, []))
    failed = [key for key in ids if key.startswith("env") or key in bad]
    assert [r["id"] for r in report["checks"]] == ids
    assert [r["id"] for r in report["checks"] if not r["ok"]] == failed
    assert [r["check_id"] for r in report["scenarios"][0]["blockers"]] == failed
    assert report["status"] == "blocked"
    timings = report.pop("timings")
    for row in report["checks"]:
        del row["duration_ms"]
    return {
        "mode": mode,
        "workers": workers,
        "cap": cap,
        "total": timings["total_ms"],
        "checks": timings["checks_ms"],
        "attempts": len(attempts),
        "hits": len(hits),
        "connect": sorted(set(attempts)),
        "report": json.loads(json.dumps(report).replace(base, "http://loopback")),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap", type=int, default=0)
    parser.add_argument("--modes", nargs="+", default=["down", "recover", "hang", "slow", "mixed"])
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    previous = {}
    if args.compare:
        for line in args.compare.read_text(encoding="utf-8-sig").splitlines():
            item = json.loads(line)
            previous[item["mode"], item["workers"]] = item["report"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "plan.json").write_text(json.dumps(PLAN), encoding="utf-8")
        for mode in args.modes:
            for workers in (1, 2):
                result = run(root, mode, workers, args.cap)
                print(json.dumps(result), flush=True)
                if args.compare:
                    assert result["report"] == previous[mode, workers]
