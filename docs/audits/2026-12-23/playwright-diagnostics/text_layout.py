"""Paired selector kernels on one synthetic document. No installed driver edits."""

import argparse
import ast
import hashlib
import json
import subprocess
from importlib.metadata import version
from pathlib import Path
from statistics import median

from playwright.sync_api import sync_playwright

BASE = "c8f6bc40079e91836402ce63f956dfdf76659e42"
SOURCE = "src/testence/engine/rendered_text.py"
ROOT = Path(__file__).resolve().parents[4]
WRAPPED = '<div style="font:16px monospace;width:6ch"><span>Order</span> <span>saved</span></div>'
SHAPES = {
    "one": "Order saved",
    "two": "<b>Order </b><i>saved</i>",
    "gap": "<b>Order</b> <i>saved</i>",
    "many": "".join(f"<span>{c}</span>" for c in "Order saved"),
    "wrap": WRAPPED,
}
LOOPS = 200
BLOCKS = 12
SAMPLE = """([loops,token])=>{
    let styles=0, ranges=0, spellings=0;
    function countStyle390(el){ ++styles; return window.getComputedStyle(el); }
    function countRange390(){ ++ranges; return document.createRange(); }
    function countText391(el){ ++spellings; return el.innerText; }
    const selector=__SELECTOR__;
    const root=document.querySelector('#target');
    const start=performance.now();
    let matches=0;
    for(let i=0;i<loops;++i)
        if(selector.query(root,token)===root) ++matches;
    return {styles,ranges,spellings,matches,ms:performance.now()-start};
}"""


def selector(data):
    tree = ast.parse(data)
    values = [
        ast.literal_eval(s.value)
        for s in tree.body
        if isinstance(s, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "SELECTOR" for t in s.targets)
    ]
    (script,) = values
    assert isinstance(script, str)
    return script


def sample(page, script, loops, *, meter=False):
    if meter:
        assert all(
            name not in script for name in ("countStyle390", "countRange390", "countText391")
        )
        assert script.count(".innerText") == script.count("parent.innerText")
        script = (
            script.replace("getComputedStyle(", "countStyle390(")
            .replace("document.createRange()", "countRange390()")
            .replace("parent.innerText", "countText391(parent)")
        )
    return page.evaluate(SAMPLE.replace("__SELECTOR__", script), [loops, 'x"Order saved"'])


def paired(page, scripts, markup, reverse):
    page.set_content("<main>" * 6 + f'<div id="target">{markup}</div>' + "</main>" * 6)
    counts = {}
    for key, script in scripts.items():
        counter = sample(page, script, 1, meter=True)
        assert counter["matches"] == 1 and counter["styles"] > 0 and counter["ranges"] > 0
        counts[key] = {k: counter[k] for k in ("styles", "ranges", "spellings")}
        assert sample(page, script, 100)["matches"] == 100
    pairs = []
    for block in range(BLOCKS):
        first = (block + int(reverse)) % 2
        times = {}
        for index in (first, 1 - first):
            key = ("base", "candidate")[index]
            result = sample(page, scripts[key], LOOPS)
            assert result["matches"] == LOOPS and result["ms"] > 0
            times[key] = result["ms"]
        pairs.append(times)
    return dict(
        counts=counts,
        pairs=pairs,
        median_ms={key: median(pair[key] for pair in pairs) for key in scripts},
        faster=sum(pair["candidate"] < pair["base"] for pair in pairs),
    )


def run(page, reverse):
    scripts = {
        "base": selector(subprocess.check_output(["git", "show", BASE + ":" + SOURCE], cwd=ROOT)),
        "candidate": selector((ROOT / SOURCE).read_bytes()),
    }
    page.set_content('<div id="target">Order<i hidden> </i>saved</div>')
    defect = {k: sample(page, s, 1)["matches"] for k, s in scripts.items()}
    assert defect == dict(base=1, candidate=0), defect
    page.set_content(f'<div id="target">{WRAPPED}</div>')
    wrap = page.evaluate("""()=>{
        const root=document.querySelector('#target > div'), range=document.createRange();
        range.selectNodeContents(root.childNodes[1]);
        return {width: range.getBoundingClientRect().width,
            positive:Array.from(range.getClientRects()).some(r=>r.width>0 && r.height>0),
            wrapped:root.lastChild.getBoundingClientRect().top>root.firstChild.getBoundingClientRect().top};
    }""")
    assert wrap["wrapped"]
    wrap["matches"] = {k: sample(page, s, 1)["matches"] for k, s in scripts.items()}
    assert wrap["matches"] == dict(base=1, candidate=1), wrap
    report = {}
    for name, markup in SHAPES.items():
        row = paired(page, scripts, markup, reverse)
        counts = row["counts"]
        assert counts["base"]["spellings"] == 0
        assert counts["candidate"]["spellings"] == int(name == "wrap" and not wrap["positive"])
        assert counts["candidate"]["ranges"] == 1
        assert counts["candidate"]["styles"] < counts["base"]["styles"]
        if name != "one":
            assert counts["base"]["ranges"] >= 2
        report[name] = row
    return dict(
        base=BASE,
        playwright=version("playwright"),
        reverse=reverse,
        sha256={k: hashlib.sha256(s.encode()).hexdigest() for k, s in scripts.items()},
        loops=LOOPS,
        blocks=BLOCKS,
        defect=defect,
        wrap=wrap,
        shapes=report,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            result = run(browser.new_page(), args.reverse)
            result["chromium"] = browser.version
        finally:
            browser.close()
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, allow_nan=False)
    for name, row in result["shapes"].items():
        print(name, row["counts"], row["median_ms"], row["faster"])
