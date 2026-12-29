"""Long synthetic UI run. One new API session per case. The four workers share no state."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from testence.ci import evaluate_ci  # noqa: E402
from testence.export import LoadedRun  # noqa: E402
from testence.loopback import LoopbackHTTPServer  # noqa: E402
from testence.metrics import load_run as load_run  # noqa: E402  # shared by the other scale probes
from testence.timing_aggregate import load_aggregate  # noqa: E402

FORM = """<!DOCTYPE html><label>Order<input></label>
                    <button>Save</button><output data-testid="message">Pending</output>
                    <script>document.querySelector("button").onclick=async(event)=>{
                        if(!event.isTrusted) return;
                        const value=document.querySelector("input").value;
                        const response=await fetch("/save",{method:"POST",body:value});
                        if(response.ok) document.querySelector("output").textContent="Saved";
                    }</script>"""

PLAN = {
    "schema": "testence/planspec/2",
    "id": "session.scale",
    "project_id": "session-scale",
    "title": "One isolated session per order",
    "scenarios": [{"id": "save", "title": "Save an order", "claims": ["visible", "stored"]}],
    "claims": [
        {"id": "visible", "statement": "Save changes Pending to Saved", "oracles": ["ui"]},
        {"id": "stored", "statement": "My order is persisted in my session", "oracles": ["api"]},
    ],
    "assertions": [
        {"id": "a.visible", "claim_id": "visible", "oracle": "ui", "expected": "Saved"},
        {"id": "a.stored", "claim_id": "stored", "oracle": "api"},
    ],
    "x-testence-ui": {
        "a.visible": {
            "check": "expect_text",
            "target": "testid='message'",
            "actions": [
                {"method": "fill", "target": "role='textbox' name='Order'"},
                {"method": "click", "target": "role='button' name='Save'"},
            ],
        }
    },
}

TEST = """import os
from pathlib import Path

import pytest
import testence
from testence.engine import Target
from testence.oracle import ExpectedState

assert Path(testence.__file__).resolve().parent.parent == Path(os.environ["PYTHONPATH"])

@pytest.mark.parametrize("number", range(CASES))
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["visible","stored"])
def test_save(ex,testence_api,number):
    value=f"order-{number}"
    message=Target("testid","message")
    try:
        assert testence_api.get_fresh("/state").json=={"order":None}
        ex.goto("/form")
        ex.expect_text(message,"Pending")
        ex.fill(Target("role","textbox",name="Order"),value)
        ex.click(Target("role","button",name="Save"))
        ex.expect_text(message,"Saved",assertion_id="a.visible",claim_id="visible")
        ex.verify_state("stored", lambda:testence_api.get_fresh("/state"),
            ExpectedState.fields("my order",{"order":value}),assertion_id="a.stored",claim_id="stored")
    finally:
        assert testence_api.delete("/state").status==204
        assert testence_api.get_fresh("/state").json=={"order":None}
"""


START_PROBE = """import time
from pathlib import Path

import pytest

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item):
    worker = item.config.workerinput["workerid"]
    if not getattr(item.config, "_probe_started", False):
        item.config._probe_started = True
        delay = int(worker.removeprefix("gw")) * OFFSET_MS
        Path(f"start-{worker}.txt").write_text(str(delay), encoding="utf-8")
        if delay:
            time.sleep(delay / 1000)
"""


class TargetApp(BaseHTTPRequestHandler):
    lock = threading.Lock()
    orders = {}
    sessions = set()
    writes = Counter()
    counts = Counter()

    def log_message(self, *args):
        pass

    def send(self, status, data="", kind="application/json", cookie=None):
        body = data.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", f"session={cookie}; HttpOnly; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def serve(self):
        if self.path not in ("/login", "/state", "/form", "/save"):
            self.send(404)
            return
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        with self.lock:
            self.counts[self.command + " " + self.path] += 1
            if self.path == "/login" and self.command == "POST":
                cookie = f"synthetic-session-{len(self.sessions):06d}"
                self.sessions.add(cookie)
                self.send(200, "{}", cookie=cookie)
                return
            key = self.headers.get("Cookie", "").removeprefix("session=")
            if key not in self.sessions:
                self.send(401)
            elif self.path == "/form" and self.command == "GET":
                self.send(
                    200,
                    FORM,
                    "text/html",
                )
            elif self.path == "/save" and self.command == "POST":
                value = data.decode()
                self.writes[value] += 1
                self.orders[key] = value
                self.send(201, "{}")
            elif self.path == "/state" and self.command == "GET":
                self.send(200, json.dumps({"order": self.orders.get(key)}))
            elif self.path == "/state" and self.command == "DELETE":
                self.orders.pop(key, None)
                self.send(204)
            else:
                self.send(405)

    do_GET = do_POST = do_DELETE = serve


def write(file, data):
    file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def verify_form_checks(run, n):
    checks = [e for e in run.events if "form_integrity" in e]
    expected = {(t.proof_id, t.variant_id) for t in run.tests}
    if (
        len(expected) != n
        or len(checks) != n
        or {(e.get("proof_id"), e.get("variant_id")) for e in checks} != expected
        or any(
            e["kind"] != "note"
            or e["form_integrity"] != "ok"
            or type(e.get("form_check_us")) is not int
            or e["form_check_us"] < 0
            for e in checks
        )
    ):
        raise RuntimeError("Missing or invalid form integrity evidence")


def measure(args, root, url):
    run_id = "session-" + root.name
    write(
        root / "testence.json",
        {
            "project_id": "session-scale",
            "base_url": url,
            "auth": "api-session",
            "api_login_path": "/login",
        },
    )
    write(root / "plan.json", PLAN)
    test = TEST.replace("CASES", str(args.cases))
    if args.channel:
        test = test.replace(
            "    value=",
            '    assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]\n'
            "    value=",
        )
    (root / "test_save.py").write_text(test, encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    probes = []
    if args.offset_ms is not None:
        probes.append(START_PROBE.replace("OFFSET_MS", str(args.offset_ms)))
    if args.check_integrity:
        probes.append(Path(__file__).with_name("session_form.py").read_text(encoding="utf-8"))
    if probes:
        (root / "conftest.py").write_text("\n".join(probes), encoding="utf-8")
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")},
        "PYTHONPATH": str(args.source.resolve()),
        "PYTEST_ADDOPTS": "",
        "TESTENCE_USER": "synthetic@example.test",
        "TESTENCE_PASSWORD": "synthetic-only",
        "TESTENCE_DEBUG_PORT": "0",
        "TESTENCE_RUNS_ROOT": str(root / "runs"),
        "TESTENCE_RUN_ID": run_id,
    }
    if args.check_integrity:
        env["BENCH_FORM_SHA256"] = hashlib.sha256(FORM.encode()).hexdigest()
    if args.channel:
        env["TESTENCE_BROWSER_CHANNEL"] = args.channel
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "test_save.py",
        "-n",
        "4",
        "--testence-headless",
        "--maxfail=1",
    ]
    if not args.fresh_process:
        cmd.insert(-1, "--testence-browser-reuse")
    start_utc = time.time_ns()
    started = time.perf_counter_ns()
    with (root / "pytest.log").open("w") as log:
        proc = subprocess.run(
            cmd, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=3600
        )
    exited = time.perf_counter_ns()
    exit_utc = time.time_ns()
    seconds = round((exited - started) / 1e9, 3)
    path = root / "runs" / run_id
    evaluating = time.perf_counter_ns()
    receipt = evaluate_ci(
        run_dir=path, run_id=run_id, test_exit=proc.returncode, ui_plan=root / "plan.json"
    )
    evaluated = time.perf_counter_ns()
    write(root / "ci.json", receipt)
    report = load_aggregate(path)
    run = LoadedRun.from_directory(path)
    variants = sorted(t.variant_id for t in run.tests)
    verified = sum(t.assurance == "verified" and not t.reruns for t in run.tests)
    n = args.cases
    row = {
        "run_id": run_id,
        **({"channel": args.channel} if args.channel else {}),
        "seconds": seconds,
        "clock": {
            "start_utc_ns": start_utc,
            "exit_utc_ns": exit_utc,
            "pytest_ms": round((exited - started) / 1e6, 3),
            "evaluate_ci_ms": round((evaluated - evaluating) / 1e6, 3),
            "through_ci_ms": round((evaluated - started) / 1e6, 3),
        },
        "pytest": proc.returncode,
        "ci": receipt["final_exit"],
        "verified": verified,
        "variants": len(set(variants)),
        "variant_sha256": hashlib.sha256(json.dumps(variants).encode()).hexdigest(),
        "test_sha256": hashlib.sha256((root / "test_save.py").read_bytes()).hexdigest(),
        "plan_sha256": hashlib.sha256((root / "plan.json").read_bytes()).hexdigest(),
        "counts": dict(TargetApp.counts),
        "timing": report,
    }
    print(run_id, seconds, proc.returncode, verified, flush=True)
    assert proc.returncode == receipt["final_exit"] == 0, "see pytest.log and ci.json"
    assert not run.integrity_errors and not report["issues"] and len(report["workers"]) == 4
    assert len(run.tests) == len(set(variants)) == verified == report["attempts"] == n
    assert TargetApp.counts == {
        "POST /login": n,
        "GET /state": 3 * n,
        "GET /form": n,
        "POST /save": n,
        "DELETE /state": n,
    }
    assert TargetApp.writes == Counter(f"order-{i}" for i in range(n))
    assert not TargetApp.orders and len(TargetApp.sessions) == n
    if args.offset_ms is not None:
        for i in range(4):
            assert (root / f"start-gw{i}.txt").read_text() == str(i * args.offset_ms)
    ledgers = list(path.glob("run*.jsonl"))
    assert len(ledgers) == 5
    for file in ledgers:
        contents = file.read_bytes()
        assert b"synthetic-session-" not in contents and b"synthetic-only" not in contents
    if args.check_integrity:
        verify_form_checks(run, n)
        row["form_checks"] = n
    write(root / "result.json", row)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for the session benchmark")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    parser.add_argument("--cases", type=int, default=1000)
    parser.add_argument("--channel", choices=("chromium", "chromium-headless-shell"))
    parser.add_argument(
        "--check-integrity",
        action="store_true",
        help="check static HTML before launch and verify each order navigation response",
    )
    parser.add_argument("--fresh-process", action="store_true", help="launch one browser per test")
    parser.add_argument(
        "--offset-ms",
        type=int,
        choices=(0, 175),
        help="one-time start offset per worker index for the density experiment",
    )
    args = parser.parse_args()
    if args.cases < 4 or not (args.source / "testence/__init__.py").is_file():
        parser.error("need at least four cases and a Testence source tree")
    if args.check_integrity:
        if __package__:
            from .loopback_integrity import check
        else:
            from loopback_integrity import check

        status = check(args.channel or "chromium")
        if status:
            raise SystemExit(status)
    root = args.out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    with LoopbackHTTPServer(("127.0.0.1", 0), TargetApp) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            measure(args, root, f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
