"""Read the four local pages. Save sanitized maps and screenshots outside the checkout."""

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter

from testence.config import Settings
from testence.discovery import snapshot
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


class Profile(PlaywrightCdpEngine):
    calls = 0
    seconds = 0.0

    def count(self, *args, **kwargs):
        start = perf_counter()
        try:
            return super().count(*args, **kwargs)
        finally:
            self.calls += 1
            self.seconds += perf_counter() - start


def main():
    root = Path(__file__).resolve().parent
    output = root / sys.argv[1]
    output.mkdir()
    handler = partial(SimpleHTTPRequestHandler, directory=str(root / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        engine = Profile(
            f"http://127.0.0.1:{server.server_port}",
            headed=False,
            viewport={"width": 1280, "height": 900},
            capture_screenshots=True,
        )
        engine.start()
        records = []
        try:
            for repeat in range(3):
                for page in ("en-US", "ru-RU", "vue", "angular"):
                    stand = "-" in page
                    engine.goto(
                        f"/stand/index.html?locale={page}" if stand else f"/?framework={page}"
                    )
                    ready = (
                        Target("role", "heading", name="Koobiq conformance stand")
                        if stand
                        else Target("role", "button", name="Save")
                    )
                    engine.wait_for_count(ready, timeout_ms=30000)
                    engine.calls = engine.seconds = 0
                    start = perf_counter()
                    result = snapshot(engine, Settings())
                    elapsed = perf_counter() - start
                    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
                    (output / f"{page}-{repeat}.json").write_text(raw, encoding="utf-8")
                    records.append(
                        dict(
                            page=page,
                            repeat=repeat,
                            ms=round(elapsed * 1000, 2),
                            count_ms=round(engine.seconds * 1000, 2),
                            calls=engine.calls,
                            size=len(raw.encode()),
                            elements=len(result["elements"]),
                            unique=sum(e["unique"] for e in result["elements"]),
                            kits=len(result.get("components", [])),
                        )
                    )
                    if not repeat:
                        engine.screenshot(str(output / f"{page}.png"))
        finally:
            engine.stop()
            server.shutdown()
            (output / "records.json").write_text(json.dumps(records, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
