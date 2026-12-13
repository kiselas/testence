"""Paired, alternating requests on an unchanged page. No browser actions or test proof."""

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter

from discover import Profile

from testence.config import Settings
from testence.discovery import snapshot
from testence.engine import Target


def measure(engine, limit):
    engine.calls = engine.seconds = 0
    start = perf_counter()
    result = snapshot(engine, Settings(), limit=limit)
    elapsed = perf_counter() - start
    metrics = dict(
        ms=round(elapsed * 1000, 2),
        calls=engine.calls,
        count_ms=round(engine.seconds * 1000, 2),
        size=len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()),
        elements=len(result["elements"]),
        kits=len(result["components"]),
    )
    return result, metrics


def main():
    root = Path(__file__).resolve().parent
    records = []
    handler = partial(SimpleHTTPRequestHandler, directory=str(root / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        engine = Profile(
            f"http://127.0.0.1:{server.server_port}",
            headed=False,
            viewport={"width": 1280, "height": 900},
        )
        engine.start()
        try:
            for i in range(10):
                for locale in ("en-US", "ru-RU"):
                    engine.goto(f"/stand/index.html?locale={locale}")
                    engine.wait_for_count(
                        Target("role", "heading", name="Koobiq conformance stand"), timeout_ms=30000
                    )
                    order = (1, 60) if (i % 2 == 0) == (locale == "en-US") else (60, 1)
                    pair = {limit: measure(engine, limit) for limit in order}
                    full, limited = pair[60][0], pair[1][0]
                    equivalent = (
                        len(full["components"]) == 14
                        and full["components"] == limited["components"]
                        and full["aria"] == limited["aria"]
                        and full["elements"][:1] == limited["elements"]
                    )
                    records.append(
                        dict(
                            locale=locale,
                            first=order[0],
                            equal=equivalent,
                            full=pair[60][1],
                            limited=pair[1][1],
                        )
                    )
        finally:
            engine.stop()
            server.shutdown()
            with (root / sys.argv[1]).open("x", encoding="utf-8") as file:
                json.dump(records, file, indent=2)
    return int(not all(row["equal"] for row in records))


if __name__ == "__main__":
    sys.exit(main())
