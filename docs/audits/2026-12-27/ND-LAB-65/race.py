"""Synthetic negative controls. A field that still matches never uniquely holds filed."""

import json
import os
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from orders import trial

ARM = """([fault,delay]) => {
    const row=document.querySelector('section');
    clearTimeout(window.t);
    row.innerHTML='<input id="original" class="receipt" data-testid="receipt" value="draft">';
    const el=row.firstChild;
    const change=()=>{
        // Duplicate first, change value last. For the rename case the new,
        // sole match retains draft. The former match never leaves the DOM.
        el.after(el.cloneNode());
        el.nextSibling.id="second";
        if(fault==="rename") {
            el.className="elsewhere";
            el.dataset.testid="elsewhere";
        }
        el.value="filed";
    };
    if (delay < 0) change();
    else window.t=setTimeout(change,delay);
}"""


def main(src):
    sys.path[:0] = [str(src), str(trial.ROOT)]
    import testence
    from testence.assurance import ui_steps
    from testence.dsl import Actions
    from testence.dsl.steps import StepFailed
    from testence.engine import Target
    from testence.engine.playwright_cdp import PlaywrightCdpEngine

    assert Path(testence.__file__).resolve().parent.parent == src
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, browser_channel=trial.CHANNEL)
    engine.start()
    try:
        page = engine.native_page()
        page.set_content("<section class=panel></section>")
        engine.timeout_ms = 175
        totals = Counter()
        for kind, field in (
            ("testid", Target("testid", "receipt")),
            ("css", Target("css", "input.receipt")),
            ("within", Target("css", "input.receipt", within=Target("css", "section.panel"))),
        ):
            for fault, repeats in (("duplicate", 6), ("rename", 2)):
                for delay in (-1, 1, 2, 3, 4, 5):
                    for _ in range(repeats):
                        events = []
                        writer = SimpleNamespace(
                            emit=lambda kind, **data: events.append(dict(kind=kind, **data))
                        )
                        ex = Actions(engine, writer, "case")
                        page.evaluate(ARM, [fault, delay])
                        try:
                            ex.expect_value(field, "filed", claim_id="field", assertion_id="after")
                        except StepFailed:
                            result = "rejected"
                            assert events[1]["outcome"] == "failed", events[1]["outcome"]
                        else:
                            result = "false_pass"
                            assert (
                                events[1]["outcome"] == "passed"
                                and ui_steps(events)["after"] is events[0]
                            )
                        assert page.evaluate(
                            """() => [...document.querySelectorAll("input.receipt")].map(e=>e.value)"""
                        ) == (["filed", "draft"] if fault == "duplicate" else ["draft"])
                        totals[kind, fault, "static" if delay < 0 else "dynamic", result] += 1
                        if delay < 0:
                            assert result == "rejected"
        print(json.dumps([(*k, n) for k, n in sorted(totals.items())]), flush=True)
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve())
