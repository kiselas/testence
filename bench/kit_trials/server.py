"""Local production builds only. The Koobiq defect changes reported events on a separate route."""

import functools
import json
import shutil
import sys
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from cases import REFERENCE

from testence.loopback import LoopbackHTTPServer


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/stand/index.html" and parse_qs(url.query).get("stale") == ["1"]:
            self.send_response(302)
            self.send_header("Location", "/stale/index.html")
            self.end_headers()
            return
        super().do_GET()


def main(root, port):
    dist = root / "ui" / "dist"
    if not (dist / "index.html").is_file():
        raise FileNotFoundError("Build the UI before starting the server")
    for route in ("stand", "stale"):
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "sut/koobiq/dist",
            dist / route,
            dirs_exist_ok=True,
        )
    (js,) = (dist / "stale" / "assets").glob("index-*.js")
    data = js.read_bytes()
    for prefix in (b"mode: ", b"color: ", b"terms: "):
        if data.count(prefix) != 1:
            raise ValueError(f"unrecognized Koobiq build for {prefix}")
        data = data.replace(prefix, b"stale: ")
    js.write_bytes(data)
    (root / "reference.json").write_text(json.dumps(REFERENCE, indent=2))
    with LoopbackHTTPServer(
        ("127.0.0.1", port), functools.partial(Handler, directory=str(dist))
    ) as server:
        print(f"Serving {dist} on {port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
