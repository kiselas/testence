"""Paired role diagnostic costs on real click, navigation and warm reads."""

import argparse
import json
import runpy
import time
from pathlib import Path
from statistics import median, quantiles
from unittest.mock import patch

from testence.engine import Target, outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "2026-12-20/click-phases/profile_click.py")
)
SCENARIOS = probe["SCENARIOS"]
CURRENT = outcome_snapshot.fingerprint


def previous(page, locator):
    return locator.evaluate_all(PlaywrightCdpEngine._FIRST_FINGERPRINT)


def report(label, pairs):
    p50, p95 = (
        [round(fn(col), 3) for col in zip(*pairs, strict=True)]
        for fn in (median, lambda col: quantiles(col, n=20, method="inclusive")[-1])
    )
    print(
        json.dumps(
            dict(label=label, p50=p50, p95=p95, wins=sum(b < a for a, b in pairs), n=len(pairs))
        ),
        flush=True,
    )


def main(root, n, reverse, decoys):
    root.mkdir(exist_ok=False)
    probe["pages"](root)
    if decoys:
        for path in root.glob("*.html"):
            html = path.read_text(encoding="utf-8")
            path.write_text(
                html + "<section><button>Other</button></section>" * decoys, encoding="utf-8"
            )
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    rows = []
    engine.start()
    try:
        page = engine.native_page()
        print(page.context.browser.version, flush=True)
        with EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as writer:
            for i in range(-1, n):
                for name in SCENARIOS[i % 3 :] + SCENARIOS[: i % 3]:
                    first = (i + reverse) % 2
                    for arm in (first, 1 - first):
                        case = f"{'warm' if i < 0 else 'run'}-{name}-{i}-{arm}"
                        with patch.object(
                            outcome_snapshot, "fingerprint", (previous, CURRENT)[arm]
                        ):
                            started = time.perf_counter_ns()
                            sample = probe["sample"](root, engine, writer, case, name, True)
                            sample["cycle"] = time.perf_counter_ns() - started
                            # Charge any deferred main-world setup to the same trial.
                            current = previous(page, engine._locate(probe["BUTTON"]))
                            sample["with_main"] = time.perf_counter_ns() - started
                            assert current["testid"] == "dishes" and current["classes"] == ["after"]
                            rows.append(dict(sample, arm=arm))
            for name in probe["CONTROL"]:
                for arm in (0, 1):
                    with patch.object(outcome_snapshot, "fingerprint", (previous, CURRENT)[arm]):
                        rows.append(
                            probe["sample"](root, engine, writer, f"{name}-{arm}", name, True)
                        )
        probe["validate"](root / "steps/run.jsonl", rows)
        (root / "times.json").write_text(json.dumps(rows, indent=2))
        for name in SCENARIOS:
            arms = [
                [
                    r
                    for r in rows
                    if r["scenario"] == name and r["arm"] == arm and r["case"].startswith("run")
                ]
                for arm in (0, 1)
            ]
            for metric in ("fingerprint", "through_result", "cycle", "with_main"):
                report(
                    name + "/" + metric,
                    [[r[metric] / 1e6 for r in pair] for pair in zip(*arms, strict=True)],
                )
        for size in (1, 250):
            page.set_content(
                "<section><button>Other</button></section>" * size + probe["BUTTON_HTML"]
            )
            for name, label in (("ready", "Open dishes"), ("absent", "Missing")):
                target = Target("role", "button", name=label)
                samples = []
                for i in range(-4, 60):
                    times = [0, 0]
                    pair = []
                    for arm in ((i + reverse) % 2, 1 - (i + reverse) % 2):
                        with patch.object(
                            outcome_snapshot, "fingerprint", (previous, CURRENT)[arm]
                        ):
                            start = time.perf_counter_ns()
                            result = engine.element_fingerprint(target)
                            times[arm] = (time.perf_counter_ns() - start) / 1e6
                            pair.append(result)
                    assert pair[0] == pair[1] and bool(result) == (name == "ready")
                    if i >= 0:
                        samples.append(times)
                report(f"{size}/{name}", samples)
    finally:
        engine.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=int, default=16)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--decoys", type=int, default=0)
    args = parser.parse_args()
    main(args.out.resolve(), args.pairs, args.reverse, args.decoys)
