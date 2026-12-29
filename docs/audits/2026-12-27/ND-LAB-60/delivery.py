"""One capture format for repeated navigations and the four-worker order lab."""

import io
import json
import os
import time
from itertools import count
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODES = ("split", "joined")
PAIRS = 4


def preload():
    return os.environ.get("NODE_OPTIONS", "") + f' --require="{(HERE / "phases.cjs").as_posix()}"'


def now():
    return time.perf_counter_ns() / 1e6


def monitor(handler, mode, records):
    assert mode in (*MODES, "control")
    numbers = count(1)
    original = handler.do_GET

    class Measured(handler):
        def do_GET(self):
            if self.path != "/form" and ".html?" not in self.path:
                return original(self)
            self.row = dict(id=next(numbers), path=self.path, begin=now())
            sink = self.wfile
            try:
                if mode == "joined":
                    self.wfile = io.BytesIO()
                if mode == "control" and self.row["id"] == 1:
                    time.sleep(0.14)
                original(self)
                if mode == "joined":
                    sink.write(self.wfile.getvalue())
                self.row["done"] = now()
                records.append(self.row)
            finally:
                self.wfile = sink

        def end_headers(self):
            if hasattr(self, "row"):
                self.send_header("X-Lab-Id", str(self.row["id"]))
                self.row["ready"] = now()
            super().end_headers()

    return Measured


def save(path, rows):
    with path.open("x") as stream:
        json.dump(sorted(rows, key=lambda r: r["id"]), stream)
