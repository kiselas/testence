"""An explicit authoring comparison for a flat report history, never a runtime rewrite."""

import argparse
import json
import math
import statistics
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from probe import tick

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine

LABEL = "#42 · XLSX"
SCOPE = ".report-columns > div:last-child"
ROW = f'{SCOPE} li:has(strong:text-is("{LABEL}"))'
HEADING = f'{SCOPE} li strong:text-is("{LABEL}")'
LIST = Target("css", ROW)
OWNER = Target("css", f"{HEADING} >> xpath=ancestor::li[1]")
TARGETS = {
    "combined": (Target("css", ROW + " strong"), Target("css", ROW + " .status-pill")),
    "within": (Target("css", "strong", within=LIST), Target("css", ".status-pill", within=LIST)),
    "heading": (Target("css", "strong", within=OWNER), Target("css", ".status-pill", within=OWNER)),
}

PAGE = """([n,position])=>{
    const row=(heading,state,key)=>'<li data-kind="'+key+'"><div><strong>'+heading+
      '</strong><small>Today</small></div><span class="status-pill">'+state+
      '</span><button>Download</button></li>';
    const other=row("#42 · XLSX old","Ready","other");
    const markup=row("#42 · XLSX","Ready","chosen");
    document.body.innerHTML='<section class="report-columns"><div><ul>'+markup+
      '</ul></div><div><h3>History</h3><ul>'+other.repeat(position)+markup+
      other.repeat(n-position-1)+'</ul></div></section>';
    window.list=document.querySelector(".report-columns > div:last-child ul");
    window.chosen=list.querySelector('[data-kind="chosen"]');
    window.statusNode=window.chosen.querySelector('.status-pill');
    void statusNode.offsetWidth;
    return list.children.length;
}"""


def require(engine, targets):
    heading, state = targets
    engine.expect_text(heading, LABEL, timeout_ms=1500)
    engine.expect_text(state, "Ready", timeout_ms=1500)


def controls(engine, page):
    for name, targets in TARGETS.items():
        heading, state = targets
        assert page.evaluate(PAGE, [4, 1]) == 4
        require(engine, targets)
        assert engine._locate(heading).evaluate("e => e === chosen.querySelector('strong')")
        assert engine._locate(state).evaluate("e => e === statusNode")
        page.evaluate("list.appendChild(chosen)")
        require(engine, targets)
        for corruption in (
            "statusNode.textContent='Pending'",
            "statusNode.innerHTML='<span hidden>Ready</span>';statusNode.style.cssText='display:block;height:10px'",
            "chosen.querySelector('strong').textContent='#42 · XLSX other'",
            "chosen.remove()",
        ):
            page.evaluate(PAGE, [4, 2])
            page.evaluate("()=>{" + corruption + "}")
            try:
                engine.expect_text(state, "Ready", timeout_ms=500)
            except AssertionError as exc:
                assert isinstance(exc.__cause__, PlaywrightTimeout)
            else:
                raise AssertionError(f"{name} accepted {corruption}")
        for corruption in (
            "list.append(chosen.cloneNode(true))",
            "chosen.append(statusNode.cloneNode(true))",
        ):
            page.evaluate(PAGE, [4, 1])
            page.evaluate("()=>{" + corruption + "}")
            try:
                engine.expect_text(state, "Ready", timeout_ms=500)
            except PlaywrightError as exc:
                assert "strict mode violation" in str(exc)
            else:
                raise AssertionError(f"{name} accepted duplicate")
        print(name, "controls passed", flush=True)


def task(cdp):
    return (
        next(
            m["value"]
            for m in cdp.send("Performance.getMetrics")["metrics"]
            if m["name"] == "TaskDuration"
        )
        * 1000
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.start()
    try:
        page = engine._require_page()
        controls(engine, page)
        cdp = engine._context.new_cdp_session(page)
        cdp.send("Performance.enable", {"timeDomain": "threadTicks"})
        with args.out.open("x", encoding="utf-8") as stream:
            for n in (1000, 50, 1) if args.reverse else (1, 50, 1000):
                page.evaluate(PAGE, [n, 0])
                for targets in TARGETS.values():
                    require(engine, targets)
                group = []
                for i in range(24):
                    index = (0, n // 2, n - 1)[(i // 3) % 3]
                    assert page.evaluate(PAGE, [n, index]) == n
                    names = list(TARGETS)
                    names = names[i % 3 :] + names[: i % 3]
                    if args.reverse:
                        names.reverse()
                    for name in names:
                        before = task(cdp)
                        start = tick()
                        require(engine, TARGETS[name])
                        elapsed = tick() - start
                        work = task(cdp) - before
                        row = dict(
                            n=n,
                            index=index,
                            i=i,
                            name=name,
                            ms=elapsed,
                            task=work,
                            reverse=args.reverse,
                        )
                        print(json.dumps(row), file=stream, flush=True)
                        group.append(row)
                    assert page.evaluate(
                        "pos=>list.children[pos]===chosen && statusNode.innerText==='Ready'", index
                    )
                for name in TARGETS:
                    arm = [r for r in group if r["name"] == name]
                    ms = sorted(r["ms"] for r in arm)
                    print(
                        n,
                        name,
                        len(ms),
                        *[
                            round(v, 2)
                            for v in (
                                sum(ms),
                                statistics.median(ms),
                                ms[math.ceil(0.95 * len(ms)) - 1],
                                sum(r["task"] for r in arm),
                            )
                        ],
                        flush=True,
                    )
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
