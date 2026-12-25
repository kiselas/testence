"""Serve this run's RU build on loopback with the same banquet API as Vite dev."""

import os
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def serve(dist, output):
    from stand.report_session import wait_ready

    dist = dist.resolve(strict=True)
    assert dist.parent == output.resolve(strict=True) and dist.name.startswith("vite-")
    assert (dist / "index.html").is_file()
    node = shutil.which("node")
    assert node
    with socket.socket() as test:
        test.bind(("127.0.0.1", 15167))
    started = time.monotonic()
    args = [
        node,
        "node_modules/vite/bin/vite.js",
        "preview",
        "--host",
        "127.0.0.1",
        "--port",
        "15167",
        "--strictPort",
        "--outDir",
        str(dist),
    ]
    with subprocess.Popen(
        args,
        cwd=Path(os.environ["ND058_APP_ROOT"]) / "frontend",
        env={**os.environ, "VITE_API_PROXY_TARGET": "http://127.0.0.1:18066"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as ui:
        try:
            wait_ready(ui, 15167)
            (output / "preview-ms.txt").write_text(
                str(round((time.monotonic() - started) * 1000)), encoding="utf-8"
            )
            yield
        finally:
            if ui.poll() is None:
                ui.terminate()
            ui.wait(timeout=12)
