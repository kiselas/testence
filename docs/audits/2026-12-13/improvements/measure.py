"""Paired first snapshots, two locales, production-built Koobiq page."""

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path("bench/sut/koobiq").resolve()))
from server import serve  # noqa: E402

from testence.config import Settings
from testence.discovery import snapshot
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


class Profile(PlaywrightCdpEngine):
    counts = 0
    settle_ms = 0.0

    def settle(self, *args, **kwargs):
        start = time.perf_counter()
        try:
            return super().settle(*args, **kwargs)
        finally:
            self.settle_ms = round(1000 * (time.perf_counter() - start), 2)

    def count(self, *args, **kwargs):
        self.counts += 1
        return super().count(*args, **kwargs)


def measure(engine, compact, locale):
    engine.goto(f"/index.html?locale={locale}")
    engine.wait_for_count(
        Target("role", "heading", name="Koobiq conformance stand"), timeout_ms=30000
    )
    engine.counts = 0
    settings = Settings()
    start = time.perf_counter()
    result = snapshot(engine, settings, rows=True, components_only=compact)
    duration = round(1000 * (time.perf_counter() - start), 2)
    size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
    data = {
        "ms": duration,
        "settle_ms": engine.settle_ms,
        "bytes": size,
        "counts": engine.counts,
        "elements": len(result["elements"]),
    }
    return data, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cycles", type=int, default=10)
    args = parser.parse_args()
    if args.cycles < 2 or args.cycles % 2:
        parser.error("--cycles must be an even number of at least two")
    rows = []
    with serve() as url:
        engine = Profile(url, headed=False, viewport={"width": 1280, "height": 900})
        engine.start()
        try:
            for i in range(args.cycles):
                for locale in ("en-US", "ru-RU"):
                    first = (i % 2 == 0) == (locale == "en-US")
                    pair = {k: measure(engine, k, locale) for k in (first, not first)}
                    full, a = pair[False]
                    compact, b = pair[True]
                    hints = [
                        {key: v for key, v in hint.items() if key != "review"}
                        for hint in b["components"]
                    ]
                    ok = (
                        a["aria"] == b["aria"]
                        and len(hints) == 14
                        and a["components"] == hints
                        and full["counts"] == 60
                        and compact["counts"] == 0
                        and b["elements"] == []
                        and "rows" not in b
                        and "rows" in a
                    )
                    rows.append(
                        dict(
                            locale=locale, compact_first=first, equal=ok, full=full, compact=compact
                        )
                    )
        finally:
            engine.stop()
    medians = {
        k: {
            m: statistics.median(r[k][m] for r in rows)
            for m in ("ms", "settle_ms", "bytes", "counts")
        }
        for k in ("full", "compact")
    }
    result = dict(
        n=len(rows),
        same=sum(r["equal"] for r in rows),
        faster=sum(r["compact"]["ms"] < r["full"]["ms"] for r in rows),
        p50=medians,
        p95={
            k: {
                m: sorted(r[k][m] for r in rows)[math.ceil(len(rows) * 0.95) - 1]
                for m in ("ms", "settle_ms")
            }
            for k in ("full", "compact")
        },
    )
    print(result)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(dict(**result, samples=rows), file, indent=2)
    return int(result["same"] != len(rows))


if __name__ == "__main__":
    sys.exit(main())
