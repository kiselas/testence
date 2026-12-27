"""Time live grouped assertions without replacing reads, selectors or fingerprints."""

import asyncio
import json
import os
import random
import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-67"))
from rows import check  # noqa: E402

REPLACE = """([delay,token]) => {
    window.ready=null;
    const before=document.querySelector('article'), after=before.cloneNode(true);
    after.id=token;
    before.querySelector('button').disabled=true;
    const start=performance.now();
    function replace(){
        before.replaceWith(after);
        window.ready=performance.now()-start;
    }
    if (delay) setTimeout(replace,delay);
    else replace();
}"""
BUSY = """() => {
    window.turns=0;
    window.work=setInterval(()=>{
        const t=performance.now();
        while(performance.now()-t<6) {}
        window.turns++;
    },30);
}"""
T = time.perf_counter_ns


def sequence(seed, n):
    rng = random.Random(seed)
    for i in range(-5, n + 15):
        delay = rng.randint(55, 145) if 0 <= i < n else rng.randint(375, 525) if i >= n + 10 else 0
        for timer in rng.sample(["driver", "loop"], 2):
            yield i, timer, delay


def verify(path, expected, measure):
    assert measure.verify(path) == len(expected)
    check(path, expected, measure.FIELDS)
    ends = {}
    for line in path.read_bytes().splitlines():
        e = json.loads(line)
        if e["kind"] == "step.end":
            case = e["test"]
            assert case not in ends and e["status"] == "ok" and e["step"] == "s1"
            op = e["operation"]
            assert op["method"] == "expect_together" and op["dispatch"] == "returned"
            fp = e["fingerprint"]
            assert fp["id"] == case and fp["tag"] == "article" and fp["testid"] == "reward", fp
            ends[case] = fp
    assert ends.keys() == expected


def run(root, trace, seed, n):
    src = HERE.parents[3] / "src"
    lab = root / "367ef28/docs/audits/2026-12-23/together"
    sys.path[:0] = [str(src), str(lab)]
    import measure
    from playwright.sync_api import Locator, Page

    import testence
    from testence.engine.playwright_cdp import PlaywrightCdpEngine
    from testence.evidence import EvidenceWriter

    assert Path(testence.__file__).resolve().parent.parent == src
    assert Path(measure.__file__).resolve().parent == lab
    out = root / f"{seed}-{trace}"
    out.mkdir()
    engine = PlaywrightCdpEngine(
        headed=False, debug_port=0, browser_channel="chromium", trace=trace
    )
    started = T()
    engine.start()
    try:
        page = engine.native_page()
        page.set_content(measure.HTML)
        page.evaluate(BUSY)
        contract = measure.contract(True)
        meta = contract.ledger_context()
        writer = EvidenceWriter(out, project_id="audit")
        expect = set()
        records = []
        get, pause = Locator.get_attribute, Page.wait_for_timeout
        fp, emit = engine.element_fingerprint, writer.emit

        def read(this, attr, *args, **kwargs):
            if attr != "data-scan":
                return get(this, attr, *args, **kwargs)
            begin = T()
            flags = get(this, attr, *args, **kwargs)
            reads.append((begin, T(), flags))
            return flags

        def wait(this, gap):
            assert this is page
            begin = T()
            if timer == "driver":
                pause(this, gap)
            else:
                this._sync(asyncio.sleep(gap / 1000))
            waits.append((begin, T(), gap))

        def fingerprint(*args, **kwargs):
            begin = T()
            item = fp(*args, **kwargs)
            fingerprints.append((begin, T()))
            return item

        def write(kind, *args, **kwargs):
            begin = T()
            result = emit(kind, *args, **kwargs)
            writes.append((begin, T(), kind))
            return result

        try:
            for i, timer, delay in sequence(seed, n):
                case = f"trial-{i + 5}-{timer}"
                expect.add(case)
                ex = measure.bind(writer, case, engine, contract, meta)
                reads, waits, fingerprints, writes = [], [], [], []
                with (
                    patch.object(Locator, "get_attribute", read),
                    patch.object(Page, "wait_for_timeout", wait),
                    patch.object(engine, "element_fingerprint", fingerprint),
                    patch.object(writer, "emit", write),
                ):
                    before = T()
                    page.evaluate(REPLACE, [delay, case])
                    start = T()
                    elapsed = measure.trial(ex, True)
                    end = T()
                actual = page.evaluate("()=>window.ready")
                assert actual is not None
                assert len(waits) == len(reads) - 1
                assert [v for _, _, v in reads] == ["row,v0,v1"] * len(waits) + ["row,v0,v1,v2"]
                assert [g for _, _, g in waits] == [12 if j < 6 else 40 for j in range(len(waits))]
                assert delay or len(reads) == 1
                assert [k for _, _, k in writes] == ["step.start", *(["assertion"] * 3), "step.end"]
                (finger,) = fingerprints
                assert (
                    reads[-1][1]
                    <= writes[1][0]
                    <= writes[3][1]
                    <= finger[0]
                    <= finger[1]
                    <= writes[-1][0]
                    <= end
                )
                writer.emit("test.end", test=case, status="passed")
                writer.unbind_test(case)
                records.append(
                    dict(
                        case=case,
                        timer=timer,
                        delay=delay,
                        i=i,
                        before=before,
                        start=start,
                        end=end,
                        actual=actual,
                        elapsed=elapsed,
                        reads=reads,
                        waits=waits,
                        fp=finger,
                        writes=writes,
                    )
                )
        finally:
            writer.close()
        turns = page.evaluate("()=>{clearInterval(window.work);return window.turns}")
        saved = engine.finish_recording(failed=False, directory=out)
        assert bool(saved) == (trace == "on") and turns
        verify(writer.path, expect, measure)
        print(writer.path, len(records), turns, flush=True)
    finally:
        engine.stop()
    (out / "observed.json").write_text(
        json.dumps(
            dict(
                records=records,
                turns=turns,
                engine_ms=(T() - started) / 1e6,
                run=writer.path.parent.name,
            )
        )
    )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    run(Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
