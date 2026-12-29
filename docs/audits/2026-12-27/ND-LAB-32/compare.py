"""Interleave registered, isolated selectors on the same one-worker save and ledger."""

import runpy
import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from testence.engine import playwright_cdp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-30"))
import shift  # noqa: E402

cycle = shift.cycle
browser = shift.browser
NESTED = b"""
    slot.innerHTML="<span>".repeat(10)+"</span>".repeat(10);
    const leaf=slot.querySelector("span:empty");
    form.addEventListener("input", e=>{
        leaf.replaceChildren(...Array.from(i+" "+e.target.value, ch=>{
            const part=document.createElement("b");
            part.textContent=ch;
            return part;
        }));
    });
"""


def scripts(root):
    return runpy.run_path(str(root / "base.py"))["SELECTOR"], playwright_cdp.SELECTOR


def summary(seq):
    return [
        round(x, 3) for x in (median(seq), quantiles(seq, n=20, method="inclusive")[-1], sum(seq))
    ]


def report(rows):
    for field in ("observed", "checks", "cycle"):
        groups = [
            [r[field] for r in rows if r["variant"] == v and r["i"] >= 0 and r["fault"] == "ok"]
            for v in (0, 1)
        ]
        a, b = groups
        assert len(a) == len(b) == 20
        diffs = [y - x for x, y in zip(a, b, strict=True)]
        print(
            field,
            summary(a),
            summary(b),
            "paired",
            round(median(diffs), 3),
            "wins",
            sum(x < 0 for x in diffs),
        )


def measure(root, size, nested, reverse):
    baseline, proposed = scripts(root)
    # Both scripts run in the same Playwright selector world. The final digit
    # of each synthetic URL is the balanced arm already verified by ND-LAB-22.
    selector = (
        """(() => {
        const versions=[BASELINE,PROPOSED];
        function selected(){
            const arm=location.pathname.slice(-1);
            if(arm!=="0" && arm!=="1") throw Error("missing comparison arm");
            return versions[Number(arm)^REVERSE];
        }
        return {
            query(root,token){return selected().query(root,token)},
            queryAll(root,token){return selected().queryAll(root,token)}
        };
    })()""".replace("BASELINE", baseline)
        .replace("PROPOSED", proposed)
        .replace("REVERSE", str(reverse))
    )
    path = root / f"save-{size}-{nested}-{reverse}"
    run = cycle.run
    data = cycle.EXTRA
    if nested:
        line = b'form.addEventListener("input",e=>slot.textContent=i+" "+e.target.value);'
        assert data.count(line) == 1
        data = data.replace(line, NESTED)

    def timed(context, direction, i, arm, fault):
        engine = context[0]
        read = engine.expect_text
        hits = []

        def observe(target, *args, **kw):
            start = perf_counter_ns()
            result = read(target, *args, **kw)
            if target.value.startswith("#preview"):
                hits.append([target.value, (perf_counter_ns() - start) / 1e6])
            return result

        with patch.object(engine, "expect_text", observe):
            row = run(context, direction, i, arm, fault)
        assert engine.native_page().url.endswith("/edit/" + row["case"])
        assert [h[0] for h in hits] == [f"#preview{k}" for k in range(30)]
        row.update(variant=arm ^ reverse, observed=sum(h[1] for h in hits))
        return row

    with (
        patch.object(playwright_cdp, "SELECTOR", selector),
        patch.object(cycle, "EXTRA", data),
        patch.object(cycle, "run", timed),
    ):
        browser.measure(path, (browser.rules._ORDINARY_FIELDS,) * 2, size, False)
    shift.receipts.challenge(path)
    report(cycle.lines(path / "cycles.jsonl"))


def probe(root):
    engine = playwright_cdp.PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        p = engine.native_page()
        pair = "[" + ",".join(scripts(root)) + "]"
        js = """([depth,parts])=>{
            const root=document.createElement("div");
            document.body.replaceChildren(root);
            let leaf=root;
            for(let i=0;i<depth;i++) leaf=leaf.appendChild(document.createElement("span"));
            for(let i=0;i<parts;i++) leaf.appendChild(document.createElement("b")).textContent="x";
            const token='x'+JSON.stringify("x".repeat(parts));
            let count=0;
            const getComputedStyle=el=>{count++;return window.getComputedStyle(el)};
            const versions=PAIR;
            const counts=versions.map(v=>{
                count=0;
                if(v.query(root,token)!==root) throw Error("missed");
                return count;
            });
            return counts;
        }""".replace("PAIR", pair)
        raw = """([depth,parts])=>{
            const root=document.querySelector("div");
            const token='x'+JSON.stringify("x".repeat(parts));
            const versions=PAIR;
            const times=[[],[]];
            for(let i=-4;i<40;i++)for(let v of [i&1,1-(i&1)]){
                const start=performance.now();
                for(let k=0;k<60;k++)if(versions[v].query(root,token)!==root)throw Error("missed");
                if(i>=0)times[v].push(performance.now()-start);
            }
            return times;
        }""".replace("PAIR", pair)
        for depth, parts in ((0, 1), (10, 12), (10, 50)):
            counts = p.evaluate(js, [depth, parts])
            times = p.evaluate(raw, [depth, parts])
            print(depth, parts, counts, *map(summary, times))
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "probe":
        probe(root)
    else:
        size, nested, reverse = map(int, sys.argv[2:])
        assert size in (2, 100) and nested in (0, 1) and reverse in (0, 1)
        measure(root, size, nested, reverse)
