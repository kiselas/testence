"""On an isolated synthetic list, compare renderer work and delivery under one timeout."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import bracket, tick
from tail import cap_tail

from testence.engine import Target, playwright_cdp
from testence.engine.playwright_cdp import PlaywrightCdpEngine

TARGET = Target("css", '.record:has(strong:text-is("Wanted")) .status')
SETUP = """size=>{
    const row=(name,value)=>'<li class="record"><strong>'+name+'</strong><span class="status">'+value+'</span></li>';
    document.body.innerHTML='<ul>'+row("Other","Ready").repeat(size-1)+row("Wanted","Pending")+'</ul>';
    window.cell=document.querySelector('li:last-child .status');
    window.changed=null;
    return document.querySelectorAll('.status').length;
}"""
ARM = """([text,delay])=>{
    cell.hidden=!text;
    cell.textContent="Pending";
    window.changed=null;
    void cell.offsetWidth;
    if (delay!==null) setTimeout(()=>{
        cell.hidden=false;
        cell.textContent='Ready';
        if (!cell.getBoundingClientRect().width) throw Error('missing layout');
        window.changed=performance.now();
    },delay);
}"""
# Count a single native CSS lookup in each selector evaluation. The counter
# is restricted to this empty synthetic tab and discarded with the browser.
COUNT = """(()=>{
    const original=Document.prototype.querySelectorAll;
    globalThis.statusReads=0;
    Document.prototype.querySelectorAll=function(...args){
        if(args[0]==='.status') ++globalThis.statusReads;
        return original.apply(this,args)
    };
    return true
})()"""


class Renderer:
    def __init__(self, engine, page):
        self.cdp = engine._context.new_cdp_session(page)
        self.browser = engine._browser.new_browser_cdp_session()
        self.cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        worlds = []

        def created(event):
            if event["context"]["auxData"]["type"] == "isolated":
                worlds.append(event["context"]["id"])

        self.cdp.on("Runtime.executionContextCreated", created)
        self.cdp.send("Runtime.enable")
        (self.world,) = worlds
        assert self.js(COUNT)

    def js(self, expression):
        result = self.cdp.send(
            "Runtime.evaluate",
            dict(expression=expression, contextId=self.world, returnByValue=True),
        )
        assert not result.get("exceptionDetails")
        return result["result"]["value"]

    def counters(self):
        processes = {
            p["id"]: p["cpuTime"] * 1000
            for p in self.browser.send("SystemInfo.getProcessInfo")["processInfo"]
            if p["type"] == "renderer"
        }
        stats = {
            m["name"]: m["value"] * 1000 for m in self.cdp.send("Performance.getMetrics")["metrics"]
        }
        return stats["TaskDuration"], processes

    def delta(self, before):
        tasks, procs = self.counters()
        first, old = before
        assert procs.keys() == old.keys() and procs
        return dict(task=tasks - first, cpu=sum(procs.values()) - sum(old.values()))

    def calibrate(self, engine, page):
        engine.expect_text(TARGET, "Pending")
        self.js("statusReads=0")
        engine.expect_visible(TARGET)
        assert self.js("statusReads") == 1
        engine.expect_text(TARGET, "Pending")
        assert self.js("statusReads") == 3
        before = self.counters()
        page.evaluate("() => new Promise(resolve=>setTimeout(resolve,300))")
        idle = self.delta(before)
        before = self.counters()
        page.evaluate("()=>{const t=performance.now()+300;while(performance.now()<t){}}")
        busy = self.delta(before)
        assert busy["task"] > idle["task"] + 100 and busy["cpu"] > idle["cpu"] + 100
        print("calibration", idle, busy, flush=True)


def measure(engine, page, meter, size, mode, delay, old):
    assert page.evaluate(SETUP, size) == size
    engine.expect_text(TARGET, "Pending")
    text = mode == "text"
    with cap_tail(engine, old) as calls:
        meter.js("statusReads=0")
        before = meter.counters()
        page.evaluate(ARM, [text, delay])
        start = tick()
        try:
            if text:
                engine.expect_text(TARGET, "Ready", timeout_ms=10000)
            else:
                engine.expect_visible(TARGET, timeout_ms=10000)
        except AssertionError as exc:
            if delay is not None or not isinstance(exc.__cause__, PlaywrightTimeout):
                print("unexpected error", size, mode, old, calls, flush=True)
                raise
            passed = False
        else:
            passed = True
        end = tick()
        work = meter.delta(before)
        reads = meter.js("statusReads")
    changed, shown, value, total = page.evaluate("""()=>[
        window.changed,!!cell.getBoundingClientRect().width,cell.textContent,
        document.querySelectorAll('.status').length]""")
    assert total == size and passed == (delay is not None) == (changed is not None)
    if passed:
        assert shown and value == "Ready"
    else:
        assert shown == text and value == "Pending" and end - start >= 9999
    assert min(calls) > 0 and reads > 0 and (2450 in calls) != old
    return dict(
        size=size,
        mode=mode,
        delay=delay,
        old=old,
        ms=end - start,
        end=end,
        changed=changed,
        reads=reads,
        windows=calls,
        **work,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--windows", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        page.evaluate(SETUP, 1)
        engine.expect_visible(TARGET)
        meter = Renderer(engine, page)
        print(engine._browser.version, flush=True)
        meter.calibrate(engine, page)
        windows = playwright_cdp._LONG_VISIBILITY_WINDOWS[: args.windows]
        workloads = [
            (size, mode, delay)
            for size in (1, 1000)
            for mode, success in (("visible", 8000), ("text", 3000))
            for delay in (success, None)
        ]
        if args.reverse:
            workloads.reverse()
        with (
            patch.object(playwright_cdp, "_LONG_VISIBILITY_WINDOWS", windows),
            args.out.open("x", encoding="utf-8") as stream,
        ):
            for index, (size, mode, delay) in enumerate(workloads):
                clocks = bracket(page)
                order = (False, True) if index % 2 else (True, False)
                pair = [measure(engine, page, meter, size, mode, delay, old) for old in order]
                clocks += bracket(page)
                lo = max(a - b - 1 for a, b, _ in clocks)
                hi = min(c - b + 1 for _, b, c in clocks)
                assert lo <= hi
                for row in pair:
                    row.update(
                        limit=args.windows,
                        reverse=args.reverse,
                        uncertainty=(hi - lo) / 2,
                        lag=None,
                    )
                    if delay is not None:
                        row["lag"] = row["end"] - row["changed"] - (lo + hi) / 2
                        assert row["lag"] >= -row["uncertainty"]
                    print(json.dumps(row), file=stream, flush=True)
                    print(
                        size,
                        mode,
                        delay,
                        "base" if row["old"] else "new",
                        *[round(row[k], 1) for k in ("ms", "task", "cpu", "reads")],
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
