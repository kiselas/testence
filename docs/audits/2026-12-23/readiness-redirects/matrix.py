"""Exercise the real scenario/check graph against synthetic routes on one loopback server."""

import json
import runpy
import socket
import sys
import tempfile
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch

from testence.contracts import load_plan
from testence.loopback import LoopbackHTTPServer
from testence.readiness import ReadinessError, check_plan_bindings, prepare_plan

HERE = Path(__file__).resolve().parent
INVENTORY = runpy.run_path(str(HERE.parent / "readiness-guards" / "definitions.py"))
PLAN = runpy.run_path(str(HERE / "timing.py"))["PLAN"]


def run(root, source, server, workers, mode):
    config, checks = INVENTORY["fixture"](source)
    refs = config["readiness"]["scenarios"]
    config["base_url"] = f"http://127.0.0.1:{server.server_port}"
    http = {k: c for k, c in checks.items() if c["type"] == "http"}
    env = {
        name: "present" for c in checks.values() if c["type"] == "env" for name in c["variables"]
    }
    for index, c in enumerate(http.values()):
        c["redirects"] = []
        if mode in ("approved", "wrong-target", "wrong-status", "missing", "body"):
            c["redirects"] = [{"status": 302, "target": "/ok" + c["path"]}]
            c.update(json_pointer="/ready", equals=True)
        if index % 2 == 0:
            c["connect_timeout_ms"] = 1000
    target = list(http)[mode] if isinstance(mode, int) else None
    server.single = http[target]["path"] if target else None
    server.mode = mode
    server.hits.clear()
    plan = root / "plan.json"
    settings = root / "testence.json"
    doc = {
        **PLAN,
        "project_id": config["project_id"],
        "scenarios": [{"id": s, "title": "Synthetic", "claims": ["cart"]} for s in refs],
    }
    plan.write_text(json.dumps(doc), encoding="utf-8")
    initial = json.dumps(config)
    settings.write_text(initial, encoding="utf-8")
    draft = check_plan_bindings(load_plan(plan), root, draft=True)
    plan.write_text(json.dumps({**doc, **draft}), encoding="utf-8")
    if target:
        # Removing the direct-only constraint must be caught before a GET.
        pins = load_plan(plan)
        del http[target]["redirects"]
        settings.write_text(json.dumps(config), encoding="utf-8")
        try:
            check_plan_bindings(pins, root)
        except ReadinessError as error:
            assert str(error) == f"readiness definition changed: {target}"
        else:
            raise AssertionError("lost direct-only constraint")
        settings.write_text(initial, encoding="utf-8")
        assert not server.hits
    with patch.dict("os.environ", env):
        report = prepare_plan(plan, root, http_workers=workers)
    paths = [c["path"] for c in http.values()]
    expected = paths + ["/ok" + p for p in paths] if mode in ("approved", "body") else paths
    assert Counter(server.hits) == Counter(expected)
    assert [c["id"] for c in report["checks"]] == list(checks)
    bad = {target} if target else (set() if mode in ("direct", "approved") else set(http))
    assert {c["id"] for c in report["checks"] if not c["ok"]} == bad
    assert [s["id"] for s in report["scenarios"]] == list(refs)
    for s in report["scenarios"]:
        lost = [k for k in refs[s["id"]] if k in bad]
        assert [b["check_id"] for b in s["blockers"]] == lost
        assert s["status"] == ("blocked" if lost else "ready")
    assert report["status"] == (
        "blocked" if any(bad.intersection(keys) for keys in refs.values()) else "ready"
    )
    assert "private" not in json.dumps(report)
    return report["summary"]["blocked"], len(expected), len(refs)


def main(source):
    class Service(BaseHTTPRequestHandler):
        def do_GET(self):
            svc = self.server
            svc.hits.append(self.path)
            mode = svc.mode
            here = self.path.startswith("/ok/")
            if self.path == svc.single or mode == "wrong-target":
                location = "/login?next=private"
            elif not here and mode in ("approved", "body", "wrong-status"):
                location = "/ok" + self.path
            else:
                location = None
            if location:
                self.send_response(307 if mode == "wrong-status" else 302)
                self.send_header("Location", location)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ready":1}' if mode == "body" else b'{"ready":true}')

        def log_message(self, *args):
            pass

    with (
        LoopbackHTTPServer(("127.0.0.1", 0), Service) as server,
        tempfile.TemporaryDirectory() as work,
    ):
        server.hits = []
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        connect = socket.socket.connect

        def local(sock, address):
            assert address == server.server_address
            return connect(sock, address)

        try:
            with patch.object(socket.socket, "connect", local):
                cfg, _ = INVENTORY["fixture"](source)
                n = sum(c["type"] == "http" for c in cfg["readiness"]["checks"])
                for workers in (1, 2):
                    blocked = total = rows = 0
                    controls = {}
                    for mode in (
                        "direct",
                        *range(n),
                        "wrong-status",
                        "wrong-target",
                        "missing",
                        "body",
                        "approved",
                    ):
                        failures, hits, count = run(Path(work), source, server, workers, mode)
                        rows += count
                        total += hits
                        if isinstance(mode, int):
                            blocked += failures
                        else:
                            controls[mode] = failures
                    print(
                        json.dumps(
                            {
                                "workers": workers,
                                "single_cases": n,
                                "single_blocked": blocked,
                                "controls": controls,
                                "rows": rows,
                                "gets": total,
                            }
                        ),
                        flush=True,
                    )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
