"""Run from the prepared copy in outputs. The mode only changes served bytes."""

import json
import os
import subprocess
import sys
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from testence.application import inspect_run

ROOT = Path(__file__).resolve().parent
CASES = {"mode", "owner", "vue", "angular"}


class Stand(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if self.server.phase == "defect":
            if path == "/" and "stale" not in parse_qs(urlsplit(self.path).query):
                self.send_response(302)
                self.send_header("Location", self.path + "&stale=1")
                self.end_headers()
                return
            elif path.startswith("/stand/assets/index-") and path.endswith(".js"):
                data = Path(self.translate_path(path)).read_bytes()
                for key in (b"mode: ", b"owner: "):
                    if data.count(key) != 1:
                        self.send_error(500, "stand mutation does not apply")
                        return
                    data = data.replace(key, b"stale: ")
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        super().do_GET()


def run(output, url, phase, index):
    run_id = f"matrix-{phase}-{index}"
    junit = output / f"{run_id}.xml"
    env = dict(
        os.environ,
        TESTENCE_BASE_URL=url,
        TESTENCE_PROJECT_ID="ui-audit",
        TESTENCE_RUN_ID=run_id,
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_AUTH="none",
    )
    start = time.perf_counter()
    with (output / f"{run_id}.log").open("w") as log:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "spec_matrix.py",
                "-q",
                "--testence-headless",
                "--testence-browser-reuse",
                "--testence-runs-root",
                str(output / "runs"),
                f"--junitxml={junit}",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=150,
            check=False,
        )
    ms = round(1000 * (time.perf_counter() - start), 1)
    report = inspect_run(output / "runs" / run_id)
    tests = list(ElementTree.parse(junit).iter("testcase"))
    failures = {
        t.get("name").removeprefix("test_"): t.find("failure").get("message", "")
        for t in tests
        if t.find("failure") is not None
    }
    defect = phase == "defect"
    expected = CASES if defect else set()
    ok = (
        proc.returncode == int(defect)
        and len(tests) == len(CASES)
        and {t.get("name") for t in tests} == {f"test_{key}" for key in CASES}
        and all(t.find("error") is None and t.find("skipped") is None for t in tests)
        and failures.keys() == expected
        and all(f"Committed result for {key}:" in msg for key, msg in failures.items())
        and report["assurance"] == {("violated" if defect else "verified"): len(CASES)}
        and not report["integrity_errors"]
    )
    return dict(
        run_id=run_id,
        ms=ms,
        ok=ok,
        rc=proc.returncode,
        failures=sorted(failures),
        assurance=report["assurance"],
        integrity_errors=report["integrity_errors"],
    )


def main():
    output = ROOT / sys.argv[1]
    output.mkdir()
    records = []
    handler = partial(Stand, directory=str(ROOT / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            for index in range(1, 4):
                for phase in ("healthy", "defect", "restored"):
                    server.phase = phase
                    row = run(output, f"http://127.0.0.1:{server.server_port}", phase, index)
                    records.append(row)
                    print(row, flush=True)
                    (output / "result.json").write_text(json.dumps(records, indent=2))
                    if not row["ok"]:
                        return 1
        finally:
            server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
