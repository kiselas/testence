"""Cross over file and loopback HTTP using byte-identical pages in fresh browsers."""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-58"))
import renderer  # noqa: E402
from renderer import trial  # noqa: E402

from testence.loopback import LoopbackHTTPServer  # noqa: E402

PAIRS = 4
N = 12


def series(root):
    root.mkdir()
    trial.inputs(root)
    pages = {f"/{n}.html": (root / f"{n}.html").read_bytes() for n in trial.SIZES}
    requests = []
    expected = [f"/{n}.html?i={i}" for i, n, _ in trial.cases(N)]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            requests.append(self.path)
            if self.path not in expected:
                self.send_error(404)
                return
            payload = pages[self.path.split("?")[0]]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in pages.items()}
    (root / "sha256.json").write_text(json.dumps(hashes))
    receipts = []
    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            for i in range(PAIRS):
                for protocol in ("file", "http")[:: (-1 if i % 2 else 1)]:
                    label = f"marked-{protocol}-{i}"
                    cmd = [
                        sys.executable,
                        "-B",
                        __file__,
                        str(root),
                        label,
                        str(N),
                        str(server.server_port),
                    ]
                    start = time.perf_counter()
                    with (root / (label + ".log")).open("x") as log:
                        run = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=240)
                    elapsed = time.perf_counter() - start
                    assert requests == (expected if protocol == "http" else [])
                    requests.clear()
                    assert all((root / k[1:]).read_bytes() == v for k, v in pages.items())
                    receipt = json.loads((root / (label + "-result.json")).read_bytes())
                    assert run.returncode == int(not receipt["ok"])
                    receipt.update(process_s=elapsed)
                    print(
                        label,
                        round(elapsed, 2),
                        receipt["ok"],
                        receipt["peak"],
                        len(receipt["slow"]),
                        flush=True,
                    )
                    receipts.append(receipt)
                    (root / "summary.json").write_text(json.dumps(receipts, indent=2))
        finally:
            server.shutdown()
            thread.join()
    assert all(r["ok"] for r in receipts)


def cell(root, label, n, port):
    assert label.split("-")[1] in ("file", "http")
    execute = partial(trial.execute, port=port if "-http-" in label else None)
    with patch.object(trial, "execute", execute):
        renderer.profile(root, label)
    ok = renderer.inspect(root, label, n)
    slow = renderer.review(root, label)
    rows = json.loads((root / (label + "-analysis.json")).read_bytes())
    summary = dict(
        label=label, ok=ok, reads=len(rows), peak=max(r["wire"] for r in rows), slow=slow
    )
    (root / (label + "-result.json")).write_text(json.dumps(summary, indent=2))
    assert ok


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
    else:
        cell(folder, sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
