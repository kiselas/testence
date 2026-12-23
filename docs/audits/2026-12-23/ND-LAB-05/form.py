"""Measure isolated semantic diagnostics on a real form in one Chromium worker."""

import argparse
import json
import runpy
import time
from pathlib import Path
from unittest.mock import patch

from testence.dsl import Actions
from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

report = runpy.run_path(str(Path(__file__).with_name("role.py")))["report"]
FIELDS = (
    Target("label", "Order"),
    Target("placeholder", "Note"),
    Target("text", "Place order"),
)
STATE = Target("text", "Saved 42 blue", exact=True)


def trial(engine, writer, case, url, first, isolated):
    ex = Actions(engine, writer, case)
    targets = FIELDS[first:] + FIELDS[:first]
    samples = []

    def capture(target):
        start = time.perf_counter_ns()
        locator = engine._locate(target)
        if isolated:
            data = outcome_snapshot.fingerprint(engine._require_page(), locator)
        else:
            data = locator.evaluate_all(engine._FIRST_FINGERPRINT)
        assert engine._valid_fingerprint(data)
        samples.append((time.perf_counter_ns() - start, data))
        return data

    with patch.object(engine, "element_fingerprint", capture):
        ex.goto(url)
        start = time.perf_counter_ns()
        for target in targets:
            ex.expect_visible(target)
        ex.fill(FIELDS[0], "42")
        ex.fill(FIELDS[1], "blue")
        ex.click(FIELDS[2])
        ex.expect_text(STATE, "Saved 42 blue", claim_id="order", assertion_id="state")
        done = time.perf_counter_ns()
        assert engine._locate(STATE).evaluate_all(engine._FIRST_FINGERPRINT)["id"] == "result"
        follow = time.perf_counter_ns()
    assert len(samples) == 7
    assert [row["id"] for _, row in samples[3:]] == ["order", "note", "submit", "result"]
    return {
        "first": samples[0][0] / 1e6,
        "warm": sum(t for t, _ in samples[3:6]) / 3e6,
        "result": (done - start) / 1e6,
        "follow": (follow - start) / 1e6,
    }, [row for _, row in samples]


def main(root, n, reverse):
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        with EvidenceWriter(root, run_id="form", worker="", project_id="synthetic") as writer:
            for size in (1, 250):
                page = root / f"form{size}.html"
                page.write_text(
                    """<!doctype html><label for=order>Order</label><input id=order>
                    <input id=note placeholder=Note>
                    <button id=submit onclick="document.querySelector('output').textContent =
                    'Saved ' + document.querySelector('#order').value + ' ' + document.querySelector('#note').value">Place order</button>
                    <output id=result>Ready</output>"""
                    + "<label>Other<input placeholder=Other></label>" * size
                )
                rows = []
                for i in range(-3, n):
                    arm = (i + reverse) % 2
                    pair = [None, None]
                    for current in (arm, 1 - arm):
                        pair[current] = trial(
                            engine,
                            writer,
                            f"form-{size}-{i}-{current}",
                            page.as_uri(),
                            i % 3,
                            current,
                        )
                    assert pair[0][1] == pair[1][1]
                    if i >= 0:
                        rows.append([r[0] for r in pair])
                for i, field in enumerate(FIELDS):
                    report(
                        f"{size}/first-{field.kind}",
                        [[a["first"], b["first"]] for a, b in rows[i::3]],
                    )
                for key in ("warm", "result", "follow"):
                    report(f"{size}/{key}", [[a[key], b[key]] for a, b in rows])
                (root / f"pairs{size}.json").write_text(json.dumps(rows, indent=2))
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=36)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.pairs, args.reverse)
