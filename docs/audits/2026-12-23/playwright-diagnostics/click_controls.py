"""Receipt integrity, single input, delayed readiness and cost of observing clicks."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from statistics import median

import click_compare as cc
import late_link as ll
from click_probe import observe

PAGE = ll.HTML.replace(
    "menu.append(link);",
    """menu.append(link);
  if (mode === "enable") {
    link.setAttribute("aria-disabled", "true");
    receipt.available = null;
    setTimeout(() => {
      link.removeAttribute("aria-disabled");
      receipt.available = performance.now();
    }, 350);
  }""",
)


def series(root, channel, watch, full):
    root.mkdir()
    path = root / "index.html"
    path.write_text(PAGE, encoding="utf-8")
    engine = ll.PlaywrightCdpEngine(
        headed=False, debug_port=0, timeout_ms=1300, browser_channel=channel
    )
    modes = [0] * 33
    if full:
        modes.extend([*ll.CONTROLS, 340, "enable"])
    rows = []
    with observe(root) if watch else nullcontext():
        try:
            engine.start()
            page = engine._require_page()
            with ll.EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
                for index, mode in enumerate(modes):
                    row = ll.measure(engine, w, page, path.as_uri(), mode, index, False)
                    if mode == "enable":
                        r = page.evaluate("window.receipt")
                        assert r["available"] is not None and r["event"] >= r["available"]
                        row["after_enable_ms"] = r["event"] - r["available"]
                    rows.append(row)
        finally:
            engine.stop()
    (root / "samples.json").write_text(json.dumps(rows), encoding="utf-8")
    ledger = root / "steps/run.jsonl"
    ll.validate(ledger, rows)
    if watch:
        events = [json.loads(line) for line in ledger.read_bytes().splitlines()]
        samples, _ = cc.receipts(root, events)
        assert len(samples) == len(rows)
        if full:
            for (phases, marks), entry in zip(samples, rows, strict=True):
                mode = entry["mode"]
                if mode in ("covered", "disabled", "hidden"):
                    assert marks[mode] > 0 and marks["retry"] > 0
                if mode in ("absent", "duplicate"):
                    assert marks == {"begin": 1, "error": 1}
                if mode == "broken":
                    assert marks["input"] == 1 and entry["observed"] == ["result"]
                if mode == "enable":
                    assert marks["disabled"] > 0 and marks["retry"] > 0 and marks["input"] == 1
                    print("release", round(entry["after_enable_ms"], 2), dict(marks))
                if mode == 340:
                    assert phases["seek"] > 0 and marks["input"] == 1
        cc.report(samples[1:33])
    return rows


def main(root):
    root.mkdir()
    cc.controls()
    for channel in ("chromium", "chromium-headless-shell"):
        times = {True: [], False: []}
        for i in range(4):
            pair = {}
            for watch in (bool(i % 2), not bool(i % 2)):
                folder = root / f"{channel}-{i}-{int(watch)}"
                rows = series(folder, channel, watch, i == 0)
                pair[watch] = [(r["case"], r["observed"], r["budgets"]) for r in rows]
                times[watch].extend(r["click_ms"] for r in rows[1:33])
            assert pair[True] == pair[False]
        for watch, ms in times.items():
            print(
                "cost",
                channel,
                "watch",
                watch,
                "n",
                len(ms),
                "total",
                round(sum(ms), 1),
                "median",
                round(median(ms), 2),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
