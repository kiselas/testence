"""Sample the event loops without adding Playwright calls to the scenario."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import capture
import phases
from playwright.sync_api import Page

MONITOR = b"""<script>
window.beat=[performance.now()];
setInterval(()=>beat.push(performance.now()),10);
</script>"""

OBSERVE = """() => {
    const [nav] = performance.getEntriesByType("navigation");
    const requests = performance.getEntriesByType("resource").filter(e=>e.initiatorType==="fetch");
    if (requests.length !== 1) throw Error("expected one fetch");
    const [r] = requests;
    return {audit:window.audit, times:{
        beats: [...beat,performance.now()],
        nav: [nav.requestStart, nav.responseStart, nav.responseEnd, nav.domContentLoadedEventEnd],
        fetch:[r.requestStart,r.responseStart,r.responseEnd]
    }};
}"""


WATCH = b"""<script>
window.delays=[];
window.observer=new PerformanceObserver(list=>{
    delays.push(...list.getEntries().map(e=>[e.startTime,e.duration]));
});
observer.observe({type:"longtask",buffered:true});
</script>"""


def measure(root, label, size):
    times = []
    watch = label.startswith("tasks")
    script = MONITOR + (WATCH if watch else b"")

    # A single bounded page task in the first warm-up tests the observer itself.
    def markup(*args):
        data = render(*args) + script
        if label == "tasksPilotWire" and not times:
            data += b"""<script>
            document.addEventListener("input", () => {
                const end = performance.now() + 75;
                while (performance.now() < end) {}
            }, {once:true});
            </script>"""
        return data

    expression_with_times = OBSERVE
    if watch:
        expression_with_times = OBSERVE.replace(
            "times:{",
            "times:{long:[...delays,...observer.takeRecords().map(e=>[e.startTime,e.duration])],",
        )
    evaluate = Page.evaluate
    lab = capture.browser.cycle.form
    render = lab.form

    def snapshot(page, expression, *args, **kwargs):
        if expression != "window.audit":
            return evaluate(page, expression, *args, **kwargs)
        start = capture.clock()
        data = evaluate(page, expression_with_times, *args, **kwargs)
        times.append(dict(start=start, end=capture.clock(), **data["times"]))
        return data["audit"]

    with (
        patch.object(Page, "evaluate", snapshot),
        patch.object(lab, "form", markup),
        patch.dict(os.environ, LAB25_BEATS="1"),
    ):
        capture.capture(root, label, size, False, True)
    with (root / label / "page.json").open("x", encoding="utf-8") as file:
        json.dump(times, file)
    assert len(times) == 48


def gap(beats, start, end):
    assert start < end
    points = [start, *(t for t in beats if start < t < end), end]
    return max(b - a for a, b in zip(points, points[1:]))


def report(path):
    rows = phases.analyze(path)
    py, node = phases.read(path / "python.json"), phases.read(path / "driver.json")
    pages = phases.read(path / "page.json")
    cycles = phases.lines(path / "cycles.jsonl")
    if path.name == "tasksPilotWire":
        assert cycles[0]["i"] == -1 and any(t >= 70 for s, t in pages[0]["long"])
        print("control", cycles[0]["case"], pages[0]["long"])
    lo, hi = phases.align(py, node)
    ticks = [t + (lo + hi) / 2 for t in node["beats"]]
    assert ticks and ticks == sorted(ticks)
    index = {(case, step, kind): stamp for case, step, kind, stamp, _ in py["steps"]}
    by_step = {(r["case"], r["step"]): r for r in rows}
    assert len(ticks) > 100
    for cycle, page in zip(cycles, pages, strict=True):
        name = cycle["case"]
        assert page["nav"] == sorted(page["nav"]) and page["fetch"] == sorted(page["fetch"])
        beats = page["beats"]
        assert beats == sorted(beats) and len(beats) >= 3
        assert index[name, "s35", "step.end"] <= page["start"] < page["end"]
        # The renderer took its last timestamp during the post-cycle evaluate.
        delta = (page["start"] + page["end"]) / 2 - beats[-1]
        browser = [x + delta for x in beats]
        duration = page["fetch"][1] - page["fetch"][0]
        long = [(a + delta, a + delta + length) for a, length in page.get("long", ())]
        if path.name.startswith("tasks"):
            assert "long" in page and all(a <= b for a, b in long)
        if cycle["fault"] != "ok" or cycle["i"] < 0:
            continue
        for n in range(1, 36):
            r = by_step[name, f"s{n}"]
            if r["wall"] < 300:
                continue
            start = index[name, r["step"], "step.start"]
            end = index[name, r["step"], "step.end"]
            assert ticks[0] <= start < end <= ticks[-1]
            print(
                "beats",
                name,
                r["step"],
                "driver",
                round(gap(ticks, start, end), 2),
                "page",
                round(gap(browser, start, end), 2) if start >= browser[0] else None,
                "page max all",
                round(max(b - a for a, b in zip(beats, beats[1:])), 2),
                "half width",
                round((page["end"] - page["start"]) / 2, 2),
                "long tasks",
                round(phases.overlap(start, end, sorted(long)), 2) if "long" in page else None,
                "dom",
                round(page["nav"][-1], 2),
                "fetch",
                round(duration, 2),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    label = sys.argv[2]
    assert label.endswith("Wire")
    if len(sys.argv) > 3:
        size = int(sys.argv[3])
        assert size in (2, 100)
        measure(root, label, size)
    report(root / label)
