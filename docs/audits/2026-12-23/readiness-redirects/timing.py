"""Measure how much of a delayed login fallback a readiness check really waits for."""

import argparse
import json
import statistics
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from testence.loopback import LoopbackHTTPServer
from testence.readiness import prepare_plan

PLAN = {
    "schema": "testence/planspec/2",
    "project_id": "redirect",
    "id": "redirect",
    "title": "Session",
    "claims": [{"id": "cart", "statement": "Cart", "oracles": ["ui"]}],
    "assertions": [{"id": "row", "claim_id": "cart", "oracle": "ui"}],
    "scenarios": [{"id": "checkout", "title": "Order", "claims": ["cart"]}],
}


def measure(root, origin, seen, baseline):
    (root / "plan.json").write_text(json.dumps(PLAN), encoding="utf-8")
    modes = ["default"] if baseline else ["default", "direct"]
    samples = {(m, k): [] for m in modes for k in ("data", "login", "back")}
    for i in range(8):
        for mode in modes if i % 2 == 0 else reversed(modes):
            for case in ("data", "login", "back"):
                checks = [
                    {"id": f"h{j}", "type": "http", "path": f"/{case}/{j}?s=private"}
                    for j in range(4)
                ]
                if mode == "direct":
                    for c in checks:
                        c["redirects"] = []
                config = {
                    "project_id": "redirect",
                    "base_url": origin,
                    "readiness": {
                        "schema": "testence/readiness/1",
                        "checks": checks,
                        "scenarios": {"checkout": [c["id"] for c in checks]},
                    },
                }
                (root / "testence.json").write_text(json.dumps(config), encoding="utf-8")
                seen.clear()
                report = prepare_plan(root / "plan.json", root)
                expected = "ready" if baseline or case == "data" else "blocked"
                assert report["status"] == expected
                assert len(report["checks"]) == 4 and all(
                    c["ok"] == (expected == "ready") for c in report["checks"]
                )
                assert [b["check_id"] for b in report["scenarios"][0]["blockers"]] == (
                    [] if expected == "ready" else [f"h{j}" for j in range(4)]
                )
                assert "private" not in json.dumps(report)
                paths = []
                for c in checks:
                    paths.append(c["path"])
                    if mode == "default":
                        if case == "login":
                            paths.append("/form?u=private")
                        if case == "back":
                            paths.extend(["/bounce" + c["path"], c["path"]])
                assert seen == paths
                if i:
                    samples[mode, case].append(report["timings"]["checks_ms"])
    for (mode, case), values in samples.items():
        print(
            json.dumps(
                {"mode": mode, "case": case, "ms": values, "median": statistics.median(values)}
            )
        )


def main(baseline):
    hits = []

    class Target(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            location = None
            if self.path.startswith("/login/"):
                location = "/form?u=private"
            elif self.path.startswith("/back/") and hits.count(self.path) == 1:
                location = "/bounce" + self.path
            elif self.path.startswith("/bounce/"):
                location = self.path[len("/bounce") :]
            elif self.path.startswith("/form?"):
                time.sleep(0.06)
            if location:
                self.send_response(302)
                self.send_header("Location", location)
            else:
                self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    with (
        LoopbackHTTPServer(("127.0.0.1", 0), Target) as server,
        tempfile.TemporaryDirectory() as work,
    ):
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            measure(Path(work), f"http://127.0.0.1:{server.server_port}", hits, baseline)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    main(parser.parse_args().baseline)
