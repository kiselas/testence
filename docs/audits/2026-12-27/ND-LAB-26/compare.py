"""Compare static wire scripts on fresh CSS snapshots and complete browser saves."""

import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch
from urllib.parse import quote

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.playwright_wait import is_simple_css

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "2026-12-26" / "ND-LAB-24"))
import browser  # noqa: E402

cycle = browser.cycle
original = PlaywrightCdpEngine._DIRECT_FINGERPRINT
compact = "\n".join(
    line.strip() for line in original.splitlines() if not line.lstrip().startswith("//")
)
scripts = original, compact


def guards(engine):
    page = engine.native_page()
    selector = ".panel button.pick"
    target = Target("css", selector)
    assert is_simple_css(page.locator(selector), selector)
    for nav in ("one", "two"):
        markup = f"""<!doctype html><button class=pick>outside</button>
        <div class=panel><main></main><button class=pick>first {nav}</button>
        <button class=pick>second {nav}</button></div>
        <script>
        const outer=document.querySelector('main').attachShadow({{mode:'open'}});
        outer.innerHTML='<div></div><button class=pick>outer {nav}</button>';
        outer.querySelector('div').attachShadow({{mode:'open'}}).innerHTML =
            '<button class=pick>inner {nav}</button>';
        </script>"""
        page.goto("data:text/html," + quote(markup))
        locator = page.locator(selector)
        for label in ("first", "replacement", "second", "outer", "inner", None):
            expected = locator.evaluate_all(engine._FIRST_FINGERPRINT) or {}
            assert expected.get("text") == (f"{label} {nav}" if label else None)
            for script in scripts:
                with patch.object(engine, "_DIRECT_FINGERPRINT", script):
                    assert engine.element_fingerprint(target) == expected
            if label == "first":
                locator.first.evaluate(
                    """(el,text)=>el.outerHTML=
                    '<button id=change role=switch class="pick b c d e f" aria-label="swap" data-testid="box">'+text+'</button>'""",
                    f"replacement {nav}",
                )
            elif label:
                locator.first.evaluate("el=>el.remove()")
    print("guards passed", *[len(s.encode()) for s in scripts])


def stats(key, pairs):
    a, b = zip(*pairs, strict=True)
    diff = [y - x for x, y in pairs]
    print(
        key,
        len(diff),
        [
            [
                round(n, 3)
                for n in (median(t), quantiles(t, n=20, method="inclusive")[-1], sum(t), max(t))
            ]
            for t in (a, b)
        ],
        "paired",
        round(median(diff), 3),
        "delta %",
        round(100 * sum(diff) / sum(a), 3),
        "faster",
        sum(v < 0 for v in diff),
    )


def preview(i, text):
    return {
        "tag": "div",
        "role": None,
        "ariaLabel": None,
        "testid": None,
        "text": text,
        "id": f"preview{i}",
        "classes": [],
    }


def pilot():
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        page = engine.native_page()
        guards(engine)
        targets = [Target("css", f"#preview{i}") for i in range(cycle.COUNT)]
        for size in (2, 100):
            page.goto("about:blank")
            page.set_content((cycle.form.form(size, 0, "ok") + cycle.EXTRA).decode())
            assert all(is_simple_css(page.locator(t.value), t.value) for t in targets)
            pairs = []
            for j in range(-2, 40):
                pair = [0, 0]
                for arm in (j % 2, 1 - j % 2):
                    text = f"fresh {j} {arm}"
                    page.locator("#unit0").fill(text)
                    with patch.object(engine, "_DIRECT_FINGERPRINT", scripts[arm]):
                        start = perf_counter_ns()
                        results = [engine.element_fingerprint(t) for t in targets]
                        pair[arm] = (perf_counter_ns() - start) / 1e6
                    assert results == [preview(i, f"{i} {text}") for i in range(len(targets))]
                if j >= 0:
                    pairs.append(pair)
            stats(size, pairs)
    finally:
        engine.stop()


def measure(root, size, reverse):
    run = cycle.run

    def timed(context, direction, i, arm, fault):
        engine = context[0]
        read = engine.element_fingerprint
        samples = []

        def observe(target):
            if target.kind != "css" or not target.value.startswith("#preview"):
                return read(target)
            start = perf_counter_ns()
            snapshot = read(target)
            samples.append((target.value, snapshot, (perf_counter_ns() - start) / 1e6))
            return snapshot

        index = arm ^ reverse
        with (
            patch.object(engine, "_DIRECT_FINGERPRINT", scripts[index]),
            patch.object(engine, "element_fingerprint", observe),
        ):
            row = run(context, direction, i, arm, fault)
        assert [(key, s) for key, s, _ in samples] == [
            (f"#preview{k}", preview(k, f"{k} box {direction} {i + 1} {fault}"))
            for k in range(cycle.COUNT)
        ]
        times = [t for _, _, t in samples]
        row.update(variant=index, snapshots=sum(times), times=times)
        return row

    with patch.object(cycle, "run", timed):
        browser.measure(
            root / f"{size}-{reverse}", (browser.rules._ORDINARY_FIELDS,) * 2, size, False
        )


def report(root):
    for size in (2, 100):
        pairs = []
        for reverse in (0, 1):
            rows = cycle.lines(root / f"{size}-{reverse}" / "cycles.jsonl")
            assert len(rows) == 48
            arms = [
                [r for r in rows if r["fault"] == "ok" and r["i"] >= 0 and r["variant"] == v]
                for v in (0, 1)
            ]
            batch = list(zip(*arms, strict=True))
            assert len(batch) == 20
            for a, b in batch:
                assert a["arm"] == reverse and b["arm"] != reverse
                assert (a["direction"], a["i"]) == (b["direction"], b["i"])
            pairs.extend(batch)
            for key in ("snapshots", "checks", "cycle"):
                stats(f"{size}-{reverse}/{key}", [(a[key], b[key]) for a, b in batch])
        for key in ("snapshots", "checks", "cycle"):
            stats(f"{size}/{key}", [(a[key], b[key]) for a, b in pairs])
        stats(
            f"{size}/read", [p for a, b in pairs for p in zip(a["times"], b["times"], strict=True)]
        )
        for pair in pairs:
            for r in pair:
                if max(r["times"]) > 100:
                    print("slow", size, r["variant"], r["case"], max(r["times"]))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if len(sys.argv) == 1:
        pilot()
    elif len(sys.argv) == 2:
        report(Path(sys.argv[1]).resolve())
    else:
        size, reverse = map(int, sys.argv[2:])
        assert size in (2, 100) and reverse in (0, 1)
        measure(Path(sys.argv[1]).resolve(), size, reverse)
