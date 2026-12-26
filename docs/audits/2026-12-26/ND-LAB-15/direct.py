"""Rotate all six orders for the old, ND-LAB-14 and ND-LAB-15 schedules."""

import json
import sys
from itertools import permutations
from pathlib import Path
from statistics import median
from unittest.mock import patch

from pilot import lab
from stages import split

from testence.engine import playwright_cdp
from testence.evidence import EvidenceWriter

WINDOWS = [(15, 85, 100, 100, 250), (99, 200, 250), (99, 240, 245)]
ORDERS = list(permutations(range(3)))


def log(stream, **row):
    print(json.dumps(row), file=stream, flush=True)


def report(label, triples, keys):
    for key in keys:
        series = [[r[arm][key] for r in triples] for arm in range(3)]
        print(
            label,
            key,
            len(triples),
            "median",
            *(round(median(t), 2) for t in series),
            "sum",
            *(round(sum(t), 2) for t in series),
            flush=True,
        )


def refresh(engine, page, stream):
    exercise = lab["exercise"]
    setup = exercise.__globals__["SETUP"]
    assert setup.count("},350);") == 1
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
    for size, delays in [(50, (260, 310, 350, 400, 480, 550)), (1000, (350,))]:
        for lag in delays:
            triples = []
            script = setup.replace("},350);", f"}},{lag});")
            for i, order in enumerate(ORDERS):
                pos = (0, size // 2, size - 1)[i % 3]
                arms = [None] * 3
                for arm in order:
                    with (
                        patch.dict(exercise.__globals__, SETUP=script),
                        patch.object(playwright_cdp, "_ROW_TEXT_WINDOWS", WINDOWS[arm]),
                        lab["schedule"](engine, 1) as windows,
                    ):
                        ms, task = exercise(engine, page, cdp, size, pos, "combined", "replace")
                    assert windows[0][0] == WINDOWS[arm][0]
                    arms[arm] = dict(ms=ms, task=task, windows=windows)
                log(stream, size=size, delay=lag, order=order, pos=pos, arms=arms)
                triples.append([split(a) for a in arms])
            report(f"refresh/{size}/{lag}", triples, ("ready", "total", "task"))


def navigate(engine, page, root, stream):
    replay = lab["replay"]
    engine.defer_render_probe = True
    targets = replay["TARGETS"]
    urls = {}
    for key in targets:
        path = root / f"{key}.html"
        path.write_text(
            "<!doctype html><meta charset=utf-8>" + replay["markup"](key, 1), encoding="utf-8"
        )
        urls[key] = path.as_uri()
    expected = []
    triples = []
    with EvidenceWriter(root, run_id="direct", worker="", project_id="synthetic") as writer:
        for i in range(-1, 36):
            for j, (key, target) in enumerate(targets.items()):
                order = ORDERS[(i + j) % 6]
                arms = [None] * 3
                prints = []
                for arm in order:
                    case = f"{key}-{i}-{arm}"
                    expected.append((case, "order", "title", "ui", "passed"))
                    with (
                        patch.object(playwright_cdp, "_ROW_TEXT_WINDOWS", WINDOWS[arm]),
                        lab["schedule"](engine, 1) as windows,
                    ):
                        times, fp = lab["original"](
                            engine, writer, page, urls[key], target, case, 1, True
                        )
                    assert windows[0][0] == WINDOWS[arm][0]
                    arms[arm] = dict(**times, windows=windows)
                    prints.append(fp)
                assert prints[0] == prints[1] == prints[2]
                log(stream, size=1, key=key, i=i, order=order, arms=arms)
                if i >= 0:
                    triples.append([split(a) for a in arms])
    events = [
        json.loads(line)
        for line in (root / "direct/run.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [
        (e["test"], e["claim_id"], e["assertion_id"], e["oracle_kind"], e["outcome"])
        for e in events
        if e["kind"] == "assertion"
    ] == expected
    assert [
        e["fingerprint"]["id"] for e in events if e["kind"] == "step.end" and e.get("fingerprint")
    ] == ["picked"] * len(expected)
    report("goto/1", triples, ("goto", "wait", "cycle", "total"))
    engine.defer_render_probe = False


def main(root):
    assert playwright_cdp._ROW_TEXT_WINDOWS == WINDOWS[2]
    root.mkdir(exist_ok=False)
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, timeout_ms=2000, debug_port=0)
    try:
        engine.start()
        page = engine.native_page()
        with (root / "timings.jsonl").open("x", encoding="utf-8") as stream:
            navigate(engine, page, root, stream)
            refresh(engine, page, stream)
    finally:
        engine.stop()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
