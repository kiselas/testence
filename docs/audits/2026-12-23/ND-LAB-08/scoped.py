"""Paired first and repeated reads with real Playwright assertions on fresh documents."""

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

report = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB-05/role.py"))["report"]
TARGETS = {
    "role": Target("role", "heading", name="Order", within=Target("testid", "chosen")),
    "nested": Target("text", "Order", exact=True, within=Target("role", "region", name="Selected")),
    "css": Target("css", 'section[data-key="chosen"] > h2'),
    "list": Target("css", 'section:has(strong:text-is("Wanted")) h2'),
}
clock = time.perf_counter_ns


def trial(engine, writer, page, url, target, case, variant, live):
    actions = Actions(engine, writer, case)
    captures = []
    native = engine.element_fingerprint

    def diagnostic(subject):
        start = clock()
        if variant and live:
            value = native(subject)
        else:
            locator = engine._locate(subject)
            if variant:
                value = outcome_snapshot.fingerprint(page, locator)
            else:
                value = locator.evaluate_all(engine._FIRST_FINGERPRINT)
        elapsed = clock() - start
        assert engine._valid_fingerprint(value) and value["id"] == "picked"
        captures.append((elapsed, value))
        return value

    with patch.object(engine, "element_fingerprint", diagnostic):
        cycle = clock()
        actions.goto(url)
        begin = clock()
        actions.expect_text(target, "Order", claim_id="order", assertion_id="title")
        done = clock()
        assert len(captures) == 1
        for _ in range(3):
            assert diagnostic(target) == captures[0][1]
        warm = clock()
        assert engine._locate(target).evaluate_all(engine._FIRST_FINGERPRINT) == captures[0][1]
        follow = clock()
    return dict(
        first=captures[0][0] / 1e6,
        result=(done - begin) / 1e6,
        cycle=(done - cycle) / 1e6,
        warm=(warm - done) / 3e6,
        follow=(follow - cycle) / 1e6,
    ), captures[0][1]


def main(root, pairs, reverse, live):
    root.mkdir(exist_ok=False)
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    try:
        engine.start()
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        with EvidenceWriter(root, run_id="scoped", worker="", project_id="synthetic") as writer:
            for n in (1000, 1) if reverse else (1, 1000):
                path = root / f"{n}.html"
                path.write_text(
                    "<!doctype html>"
                    + "<section><strong>Other</strong><h2>Order</h2></section>" * n
                    + "<section aria-label=Selected data-testid=chosen data-key=chosen><strong>Wanted</strong><h2 id=picked>Order</h2></section>"
                )
                rows = {name: [] for name in TARGETS}
                for i in range(-1, pairs):
                    keys = list(TARGETS)
                    for key in keys[i % 4 :] + keys[: i % 4]:
                        first = (i + reverse) % 2
                        arms = [None, None]
                        for arm in (first, 1 - first):
                            case = f"{n}-{key}-{i}-{arm}"
                            arms[arm] = trial(
                                engine, writer, page, path.as_uri(), TARGETS[key], case, arm, live
                            )
                        assert arms[0][1] == arms[1][1]
                        if i >= 0:
                            rows[key].append([a[0] for a in arms])
                (root / f"{n}.json").write_text(json.dumps(rows, indent=2))
                for key, records in rows.items():
                    for metric in ("first", "result", "cycle", "warm", "follow"):
                        report(f"{n}/{key}/{metric}", [[a[metric], b[metric]] for a, b in records])
        events = [
            json.loads(line)
            for line in (root / "scoped/run.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        observations = [e for e in events if e["kind"] == "assertion"]
        assert (
            len(observations)
            == len({e["test"] for e in observations})
            == 2 * len(TARGETS) * (pairs + 1) * 2
        )
        assert all(
            e["claim_id"] == "order" and e["assertion_id"] == "title" and e["outcome"] == "passed"
            for e in observations
        )
        assert [
            e["fingerprint"]["id"]
            for e in events
            if e["kind"] == "step.end" and e.get("fingerprint")
        ] == ["picked"] * len(observations)
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=16)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.pairs, args.reverse, args.live)
