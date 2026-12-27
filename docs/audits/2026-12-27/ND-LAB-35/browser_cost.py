"""Browser-only headroom on a ready synthetic document, never a save receipt."""

from statistics import median

from lookup import BASE, VERSIONS, Engine, cycle

BATCH = 64
# Compile one function per pair of scripts. The measurements cover lookups
# and construction of every complete fingerprint, not calls over CDP.
READ = """([index, value, count]) => {
    const versions = [__FIRST__, __SECOND__];
    const capture = versions[index];
    const args = Array.from({length: 30}, (_,k) => [null, '#preview' + k]);
    const results = new Array(count * args.length);
    if (document.compatMode !== "CSS1Compat") throw Error("wrong document mode");
    const start = performance.now();
    for (let j = 0; j < results.length; j++)
        results[j] = capture(args[j % 30]);
    const end = performance.now();
    for (let j = 0; j < results.length; j++) {
        const k = j % 30;
        const fp = results[j];
        if (!fp || Object.keys(fp).length !== 7 ||
            fp.tag !== 'div' || fp.role !== null || fp.ariaLabel !== null ||
            fp.testid !== null || fp.id !== 'preview' + k ||
            fp.text !== k + ' ' + value || !Array.isArray(fp.classes) || fp.classes.length)
            throw Error("wrong fingerprint " + j);
    }
    return [results.length, end - start];
}"""


def measure(page, size, mode, reverse):
    page.goto("about:blank")
    page.set_content((cycle.form.form(size, 0, "ok") + cycle.EXTRA).decode())
    scripts = (BASE, VERSIONS[mode])
    expr = READ.replace("__FIRST__", scripts[reverse]).replace("__SECOND__", scripts[1 - reverse])
    pairs = []
    for direction, i, first in cycle.schedule(True):
        text = f"row {size} {direction} {i}"
        page.locator("#unit0").fill(text)
        times = [None, None]
        for arm in (first, 1 - first):
            n, ms = page.evaluate(expr, [arm, text, BATCH])
            assert n == BATCH * 30 and ms > 0
            times[arm ^ reverse] = ms / BATCH
        assert page.evaluate("window.audit.at(-1)") == ["unit0", True]
        if i >= 0:
            pairs.append(times)
    assert len(pairs) == 20
    return pairs


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    engine = Engine(headed=False, debug_port=0, timeout_ms=1800)
    try:
        engine.start()
        page = engine.native_page()
        for size in (2, 100):
            for mode in VERSIONS:
                pairs = measure(page, size, mode, 0) + measure(page, size, mode, 1)
                a, b = zip(*pairs, strict=True)
                diffs = [y - x for x, y in pairs]
                print(
                    "browser",
                    size,
                    mode,
                    len(pairs),
                    [round(median(t), 6) for t in (a, b, diffs)],
                    sum(v < 0 for v in diffs),
                    round(sum(diffs), 5),
                )
    finally:
        engine.stop()
