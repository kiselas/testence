"""Replay the same repeated reads on loopback with two HTTP/1.0 write patterns."""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from delivery import HERE, MODES, PAIRS, monitor, preload, save

sys.path.insert(0, str(HERE.parent / "ND-LAB-59"))
from navigation import LoopbackHTTPServer, N, cell, trial  # noqa: E402


def block(root, label, pairs, mode):
    expected = [f"/{n}.html?i={i}" for i, n, _ in trial.cases(pairs)]
    pages = {f"/{n}.html": (root / f"{n}.html").read_bytes() for n in trial.SIZES}
    records = []
    seen = []

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            seen.append(self.path)
            if self.path not in expected:
                self.send_error(404)
                return
            body = pages[self.path.split("?")[0]]
            if mode == "control" and self.row["id"] == 2:
                body += b"<script>const stopAt=performance.now()+140;while(performance.now()<stopAt){}</script>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with LoopbackHTTPServer(("127.0.0.1", 0), monitor(Page, mode, records)) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            cmd = [
                sys.executable,
                "-B",
                __file__,
                str(root),
                label,
                str(pairs),
                str(server.server_port),
            ]
            env = dict(
                os.environ, NODE_OPTIONS=preload(), LAB60_NET=str(root / (label + "-net.json"))
            )
            with (root / (label + ".log")).open("x") as log:
                start = time.perf_counter()
                run = subprocess.run(
                    cmd, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=240
                )
                elapsed = time.perf_counter() - start
        finally:
            server.shutdown()
            thread.join()
    save(root / (label + "-server.json"), records)
    assert seen == expected == [r["path"] for r in records]
    assert all((root / k[1:]).read_bytes() == v for k, v in pages.items())
    receipt = json.loads((root / (label + "-result.json")).read_bytes())
    assert run.returncode == int(not receipt["ok"])
    receipt.update(process_s=elapsed)
    print(label, round(elapsed, 3), receipt["ok"], len(receipt["slow"]), flush=True)
    return receipt


def series(root, calibrate):
    root.mkdir()
    trial.inputs(root)
    if calibrate:
        cells = [("marked-http-control", 1, "control")]
    else:
        cells = [
            (f"marked-http-{mode}-{i}", N, mode)
            for i in range(PAIRS)
            for mode in MODES[:: (-1 if i % 2 else 1)]
        ]
    summaries = []
    for args in cells:
        summaries.append(block(root, *args))
        (root / "summary.json").write_text(json.dumps(summaries, indent=2))
    assert all(r["ok"] for r in summaries)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2 or sys.argv[2] == "control":
        series(folder, len(sys.argv) == 3)
    else:
        cell(folder, sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
