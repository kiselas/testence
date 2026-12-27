"""Local-only comparison of locator polling inside one ordinary Frame.click."""

import json
import sys
from pathlib import Path

import late_link as ll
from click_controls import PAGE
from click_probe import observe
from seek_report import observations, partition, summarize

MODES = ("native", "denser", "denser", "native")
DELAYS = (0, 60, 110, 135, 150, 210, 240, 300, 340, 570, 740, 920)
# Do not exercise strictness only when both matches are present immediately.
LATE_DUPLICATE = PAGE.replace(
    "if(Number(mode))", 'if(mode === "duplicate") setTimeout(mount,110); else if(Number(mode))'
)


def capture(folder, mode):
    folder.mkdir()
    page_file = folder / "index.html"
    assert LATE_DUPLICATE != PAGE
    page_file.write_text(LATE_DUPLICATE, encoding="utf-8")
    engine = ll.PlaywrightCdpEngine(
        headed=False, debug_port=0, timeout_ms=1300, browser_channel="chromium-headless-shell"
    )
    rows = []
    with observe(folder, seek=mode):
        try:
            engine.start()
            page = engine.native_page()
            with ll.EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
                for i, delay in enumerate((0, *DELAYS, *ll.CONTROLS, "enable")):
                    row = ll.measure(engine, w, page, page_file.as_uri(), delay, i, False)
                    if delay == "enable":
                        r = page.evaluate("window.receipt")
                        assert r["available"] is not None and r["event"] >= r["available"]
                        row["after_enable_ms"] = r["event"] - r["available"]
                    rows.append(row)
        finally:
            engine.stop()
    (folder / "samples.json").write_text(json.dumps(rows, allow_nan=False), encoding="utf-8")
    ll.validate(folder / "steps/run.jsonl", rows)
    return rows


def inspect(folder, mode, rows):
    path = folder / "steps/run.jsonl"
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    selected = observations(folder, events, mode, "fixture")
    click_steps = [
        e
        for e in events
        if e["kind"] == "step.end" and (e.get("operation") or {}).get("method") == "click"
    ]
    assert list(selected) == [e["seq"] for e in click_steps]
    data = {}
    for i, (delay, step, entry) in enumerate(
        zip((0, *DELAYS, *ll.CONTROLS, "enable"), click_steps, rows, strict=True)
    ):
        assert entry["mode"] == delay and entry["case"] == step["test"]
        row, wire, cost, marks = selected[step["seq"]]
        assert entry["budgets"] == [row["budget"]]
        if delay in ("hidden", "covered", "disabled", "absent", "duplicate"):
            assert not row["ok"] and not marks["input"] and entry["observed"] == ["click"]
            if delay in ("hidden", "covered", "disabled"):
                assert marks[delay] and marks["retry"]
            if delay == "duplicate":
                assert len(row["polls"]) >= 2 and row["polls"][-1]["kind"] == "error"
            continue
        assert marks["input"] == marks["done"] == marks["attempt"] == 1
        assert entry["observed"] == (["result"] if delay == "broken" else [])
        item = partition(row, wire, entry["lag_ms"])
        assert item["seek"] == cost["seek"] / 1e6
        if delay == "enable":
            assert marks["disabled"] and marks["retry"]
            # The link was in the DOM before it became enabled. Measure the
            # second marker separately, outside the mount-delay aggregate.
            lag = entry["after_enable_ms"]
            assert 0 <= lag <= entry["lag_ms"]
            released = partition(row, wire, lag)
            print(
                folder.name,
                "enable to input, ms",
                lag,
                "retry-to-check overlap, ms",
                released["retry_after_min"],
                released["retry_after_max"],
            )
        if i and type(delay) is int:
            item["total"] = entry["total_ms"]
            data[delay] = item
    assert tuple(data) == DELAYS
    return data


def main(root):
    root.mkdir()
    runs = []
    for i, mode in enumerate(MODES):
        folder = root / f"{i}-{mode}"
        rows = capture(folder, mode)
        runs.append(inspect(folder, mode, rows))
        summarize(folder.name, list(runs[-1].values()))
    for delay in DELAYS:
        print(
            "delay",
            delay,
            "total, DOM-to-input, driver CPU ms and polls in ABBA order",
            [
                [round(run[delay][key], 3) for key in ("total", "lag", "cpu", "polls")]
                for run in runs
            ],
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
