"""One browser. Observe isolated world selector stages without extra calls per read."""

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-56"))
from profile_reads import profile  # noqa: E402
from repeat import (  # noqa: E402
    CSS,
    SIZES,
    PlaywrightCdpEngine,
    Target,
    button,
    controls,
    expected,
    snapshot,
)

REPEATS = 22
MODES = ("raw", "marked", "spin", "queue")


def selector(mode):
    source = snapshot.SELECTOR
    # Return one history per document, retrieved only after all the reads.
    edits = [
        (
            "let events, count;",
            """let events, count;
    const lab = {origin:performance.timeOrigin, readings:[]};
    const active = ACTIVE;
    let current;""".replace("ACTIVE", "false" if mode == "raw" else "true "),
        ),
        (
            "function queryAll(root, token) {",
            """function queryAll(root, token) {
        if (token === 'lab57') {
            const result = root.createElement("span");
            result.textContent = JSON.stringify(lab);
            return [result];
        }
        if (active && token === 'start') {
            current = [performance.now()];
            lab.readings.push(current);
            if (SPIN && lab.readings.length === 11) {
                const end = performance.now() + 120;
                while (performance.now() < end) {}
            }
        }""".replace("SPIN", "true " if mode == "spin" else "false"),
        ),
        (
            "events.push(JSON.stringify(fingerprint(root)));",
            """if (active) current.push(performance.now());
            events.push(JSON.stringify(fingerprint(root)));
            if (active) current.push(performance.now());""",
        ),
        (
            "events = undefined;",
            """events = undefined;
            if (active && token === 'end') current.push(performance.now());""",
        ),
    ]
    for before, after in edits:
        assert source.count(before) == 1
        source = source.replace(before, after)
    if mode == "queue":
        after = "if (active && token === 'end') current.push(performance.now());"
        assert source.count(after) == 1
        source = source.replace(
            after,
            after
            + """
            if (token==='end' && lab.readings.length===10) {
                setTimeout(()=>{
                    lab.block=[performance.now()];
                    while (performance.now() < lab.block[0]+120) {}
                    lab.block.push(performance.now());
                },0);
            }""",
        )
    return source


def pulse(page, active):
    return page.evaluate(
        """active=>{
        const state = window.lab57 = {origin:performance.timeOrigin,ticks:[],hidden:document.hidden};
        document.addEventListener("visibilitychange",()=>state.hidden=true);
        if (active) state.handle=setInterval(()=>state.ticks.push(performance.now()),8);
        state.begin=performance.now();
    }""",
        active,
    )


def inputs(root):
    for size in SIZES:
        path = root / f"{size}.html"
        path.write_text(
            "<!doctype html><main id=catalog>"
            + "<div><button class=pick data-testid=buy>Other</button></div>" * (size - 1)
            + button("choice", str(size))
            + "</main>",
            encoding="utf-8",
        )


def cases(pairs):
    for i in range(pairs):
        for size in SIZES[:: (-1 if i % 2 else 1)]:
            yield i, size, CSS[i % 3 :] + CSS[: i % 3]


def execute(root, label, *, port=None):
    mode = label.split("-")[0]
    assert mode in MODES
    pairs = 1 if mode in ("spin", "queue") else int(sys.argv[3])
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    with (
        (root / (label + ".jsonl")).open("x") as log,
        patch.object(snapshot, "SELECTOR", selector(mode)),
    ):
        try:
            engine.start()
            page = engine.native_page()
            for i, size, keys in cases(pairs):
                base = (
                    (root / f"{size}.html").as_uri()
                    if port is None
                    else f"http://127.0.0.1:{port}/{size}.html"
                )
                uri = base + f"?i={i}"
                response = page.goto(uri)
                if port is not None:
                    assert response.status == 200
                assert page.url == uri
                pulse(page, mode != "raw")
                wanted = expected("choice", str(size))
                records = []
                targets = [Target("css", css) for css in keys]
                t = time.perf_counter_ns()
                for target in targets:
                    for _ in range(REPEATS):
                        records.append(engine.element_fingerprint(target))
                duration = (time.perf_counter_ns() - t) / 1e6
                state = page.evaluate("""()=>{
                    const state = window.lab57;
                    state.end=performance.now();
                    clearInterval(state.handle);
                    return state;
                }""")
                timeline = json.loads(
                    page.locator("testence_scan=lab57").text_content(timeout=1500)
                )
                errors = [(j, value) for j, value in enumerate(records) if value != wanted]
                row = dict(
                    i=i,
                    size=size,
                    css=keys,
                    mode=mode,
                    n=len(records),
                    errors=errors,
                    duration=duration,
                    state=state,
                    timeline=timeline,
                )
                print(json.dumps(row), file=log, flush=True)
        finally:
            engine.stop()


def identities(root):
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    engine.defer_render_probe = True
    with patch.object(snapshot, "SELECTOR", selector("marked")):
        try:
            engine.start()
            page = engine.native_page()
            print(page.context.browser.version, flush=True)
            controls(root, engine, page)
        finally:
            engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    name = sys.argv[2]
    if name == "init":
        folder.mkdir()
        inputs(folder)
        identities(folder)
    else:
        os.environ["LAB57_DRIVER"] = str(folder / (name + "-pulse.json"))
        os.environ["NODE_OPTIONS"] = (
            os.environ.get("NODE_OPTIONS", "") + f' --require="{(HERE / "pulse.cjs").as_posix()}"'
        )
        with patch("profile_reads.main", execute):
            profile(folder, name)
        rows = [json.loads(line) for line in (folder / (name + ".jsonl")).read_text().splitlines()]
        faults = [(r["i"], r["size"], r["errors"]) for r in rows if r["errors"]]
        print(
            name,
            len(rows),
            "documents",
            sum(r["n"] for r in rows),
            "reads",
            "faults",
            faults,
            flush=True,
        )
        if faults:
            sys.exit(1)
