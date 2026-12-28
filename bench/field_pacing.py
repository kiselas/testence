"""Compare old and elapsed-aware intervals after delayed field updates in Chromium."""

from __future__ import annotations

import json
import math
import statistics
from unittest.mock import patch

from bench.field_sample import HTML, PRIVATE, measure, require
from testence.engine import Target, playwright_cdp

ARMS = ("fixed", "paced")
SETUP = """([delay, value]) => {
    const field = document.getElementById("days");
    field.value = "";
    window.applied = 0;
    const finish = () => {field.value=value; ++window.applied;};
    if (delay === 0) finish();
    else setTimeout(finish, delay);
}"""


def fixed(index, read_ms):
    gaps = playwright_cdp._ENABLED_POLL_MS
    return gaps[min(index, len(gaps) - 1)]


def compare(engine, delay, target, expected):
    page = engine.native_page()
    samples: dict[str, list[float]] = {arm: [] for arm in ARMS}
    paths = {"fixed": fixed, "paced": playwright_cdp._field_pause_ms}
    calls = dict.fromkeys(ARMS, 0)
    pauses = dict.fromkeys(ARMS, 0)
    pause_us = dict.fromkeys(ARMS, 0)
    wins = []
    for i in range(8):
        arms = ARMS if i % 2 == 0 else ARMS[::-1]
        delta = 0.0
        for arm in (*arms, *reversed(arms)):
            probes: list[tuple[int, int, int, int, int]] = []
            with patch.object(playwright_cdp, "_field_pause_ms", paths[arm]):
                page.evaluate(SETUP, [delay, PRIVATE])
                elapsed, fp = measure(engine, target, "combined", probes=probes)
            require(fp == expected, "diagnostic changed")
            require(page.evaluate("window.applied") == 1, "missed update")
            (probe,) = probes
            misses, timeouts, count, us, native = probe
            require(not timeouts and not native and count <= misses, "unexpected probe")
            require(delay or misses == 0, "ready field needed another read")
            require(arm != "fixed" or count == misses, "missing fixed delay")
            require(0 <= us <= elapsed * 1000 + 1, "invalid pause cost")
            samples[arm].append(elapsed)
            calls[arm] += 1 + misses
            pauses[arm] += count
            pause_us[arm] += us
            delta += elapsed if arm == "fixed" else -elapsed
        wins.append(delta / 2)
    return dict(
        delay_ms=delay,
        checks_per_arm=len(samples["fixed"]),
        snapshots=calls,
        pauses=pauses,
        pause_us=pause_us,
        median_ms={k: statistics.median(v) for k, v in samples.items()},
        p95_ms={k: sorted(v)[math.ceil(0.95 * len(v)) - 1] for k, v in samples.items()},
        paired_ms_saved=statistics.median(wins),
        faster_blocks=sum(x > 0 for x in wins),
        samples_ms=samples,
    )


def main():
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=2500)
    try:
        engine.start()
        engine.native_page().set_content(HTML)
        target = Target("css", "#days")
        engine.reset_taps()
        _, expected = measure(engine, target, "combined")
        for delay in (0, 10, 18, 28, 40, 52, 80, 150, 290):
            print(json.dumps(compare(engine, delay, target, expected), allow_nan=False), flush=True)
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
