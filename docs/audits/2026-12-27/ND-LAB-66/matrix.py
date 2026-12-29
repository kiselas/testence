"""Compare static scope resolution with the pinned Playwright Locator on every fixture."""

import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from testence.engine import Target  # noqa: E402
from testence.engine.playwright_cdp import PlaywrightCdpEngine  # noqa: E402
from testence.engine.playwright_wait import is_field_css  # noqa: E402

SETUP = """layout=>{
    const row='<input class="qty" value="target">';
    const wrong='<input class="qty" value="wrong">';
    const section=x=>'<section class="panel">'+x+'</section>';
    const shadow=(el,html,mode="open")=>{
        const tree=el.attachShadow({mode});
        tree.innerHTML=html;
        return tree;
    };
    document.body.innerHTML=wrong;
    const add=html=>document.body.insertAdjacentHTML("beforeend",html);
    if(layout==='nested') add(section(section(row)));
    if(layout==='other') add('<section>'+row+'</section>');
    if(layout==='empty') add(section(''));
    if(layout==='many') add(section(row)+section(wrong));
    if(layout==='self') add('<section><input class="panel qty" value="target"></section>');
    if(layout==='hidden') add(section(row+'<textarea hidden class="qty">target</textarea>'));
    if(layout==='slotted') {
        add('<div>'+row+'</div>');
        shadow(document.body.lastChild,section('<slot></slot>'));
    }
    if(layout==='host'||layout==='closed'){
        add(section(''));
        shadow(document.body.lastChild,row,layout==='closed'?'closed':'open');
    }
    if(layout==='hostChild'||layout==='hostInside'||layout==='duplicate'){
        add(section(layout==='duplicate'?row+'<div></div>':'<div></div>'));
        const root=shadow(document.querySelector('div'),'<article></article>');
        shadow(root.firstChild,layout==='hostInside'?section(row):row);
    }
    if(layout==='inside'){
        add('<div></div>');
        shadow(document.body.lastChild,section(row));
    }
}"""


def main(root):
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium-headless-shell"
    )
    engine.start()
    try:
        page = engine.native_page()
        page.set_content("<!doctype html><body></body>")
        counts = Counter()
        for layout in (
            "nested",
            "other",
            "empty",
            "many",
            "self",
            "hidden",
            "slotted",
            "host",
            "closed",
            "hostChild",
            "hostInside",
            "duplicate",
            "inside",
        ):
            page.evaluate(SETUP, layout)
            for scope in (None, "section.panel", ".panel", "section", "div", "article", "input"):
                for css in ("input.qty", ".qty", "input", "textarea", "#absent"):
                    parent = Target("css", scope) if scope else None
                    field = Target("css", css, within=parent)
                    locator = engine._locate(field)
                    assert is_field_css(locator, css, scope)
                    ids = locator.evaluate_all("nodes=>nodes.map(el=>el.value)")
                    old = locator.evaluate_all(engine._VISIBLE_VALUE, "target")
                    new = page.evaluate(engine._VISIBLE_CSS_VALUE, [css, scope, "target"])
                    assert old == new, (layout, css, scope, ids, old, new)
                    assert (
                        len(ids) == 0
                        if new == "missing"
                        else len(ids) > 1
                        if new == "ambiguous"
                        else len(ids) == 1
                    )
                    counts[new] += 1
        print("static", dict(counts), flush=True)
        samples = {}
        for count in (3, 1000, 10000):
            page.set_content(
                "<!doctype html>"
                + '<input class="other" value="other">' * count
                + '<section class="panel"><input class="qty" value="target"></section>'
            )
            for scope in (None, "section.panel"):
                parent = Target("css", scope) if scope else None
                field = Target("css", "input.qty", within=parent)
                engine.expect_visible_value(field, "target")
                locator = engine._locate(field)
                old, new = [], []
                for i in range(60):
                    for direct in (bool(i % 2), not i % 2):
                        start = time.perf_counter_ns()
                        if direct:
                            result = page.evaluate(
                                engine._VISIBLE_CSS_VALUE, [field.value, scope, "target"]
                            )
                        else:
                            result = locator.evaluate_all(engine._VISIBLE_VALUE, "target")
                        ms = (time.perf_counter_ns() - start) / 1e6
                        assert result == "matched"
                        (new if direct else old).append(ms)

                def stats(rows):
                    return (
                        round(median(rows), 3),
                        round(sorted(rows)[math.ceil(0.95 * len(rows)) - 1], 3),
                    )

                print(
                    count,
                    scope,
                    stats(old),
                    stats(new),
                    round(median(y - x for x, y in zip(old, new, strict=True)), 3),
                    flush=True,
                )
                samples[f"{count}-{scope}"] = [old, new]
        (root / "matrix.json").write_text(json.dumps(samples))
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]))
