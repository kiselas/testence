"""CORE-296. Pair identical unsent form fills with the same per-case TLS and database proof."""

import json
import os
import sys
from pathlib import Path
from statistics import median
from time import perf_counter as clock

import loyalty_scan as scan

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine


def form(engine: PlaywrightCdpEngine) -> None:
    engine.goto("/login")
    address = Path(os.environ["ND058_OPERATOR_FILE"]).read_text(encoding="utf-8").strip()
    engine.fill(Target("placeholder", "admin@example.com"), address)
    engine.fill(Target("css", '.login-form [type="password"]'), os.environ["ND058_DEMO_PASSWORD"])
    engine.expect_visible(Target("role", "button", name="Войти", exact=True))


def sample(engine: PlaywrightCdpEngine, *, overlap: bool) -> tuple[float, str]:
    engine.reset_session()
    start = clock()
    with scan.starting_bridge() as ready:
        if overlap:
            form(engine)
        boot, read = ready()
        if not overlap:
            form(engine)
        if not scan.valid(boot["snapshot"]):
            msg = "Unexpected role or guest state"
            raise RuntimeError(msg)
        for _ in range(3):
            if read() != boot["snapshot"]:
                msg = "Fresh read disagreed"
                raise RuntimeError(msg)
    if any(record.method == "POST" for record in engine.network_log()):
        msg = "Unexpected POST during form preparation"
        raise RuntimeError(msg)
    return (clock() - start) * 1000, boot["pin"]


def main() -> None:
    engine = PlaywrightCdpEngine("http://127.0.0.1:15158", headed=False, browser_channel="chromium")
    pairs = []
    keys = set()
    engine.start()
    try:
        # Warm the static bundle and interpreter cache once. No authentication attempts.
        form(engine)
        for index in range(6):
            times = {}
            for overlap in (False, True) if index % 2 == 0 else (True, False):
                elapsed, key = sample(engine, overlap=overlap)
                if key in keys:
                    msg = "Expected a fresh TLS key"
                    raise RuntimeError(msg)
                keys.add(key)
                times["overlap" if overlap else "serial"] = round(elapsed, 2)
            pairs.append(times)
    finally:
        engine.stop()
    savings = [pair["serial"] - pair["overlap"] for pair in pairs]
    sys.stdout.write(
        json.dumps(
            {
                "pairs": pairs,
                "median_saved_ms": round(median(savings), 2),
                "pairs_saved": sum(x > 0 for x in savings),
                "keys": len(keys),
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
