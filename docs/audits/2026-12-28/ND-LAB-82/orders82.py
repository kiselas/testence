"""Two real documents per order. Both Pending reads and replacement Saved are required."""

import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "2026-12-27"
ROOT = HERE.parents[3]
TREE = Path(os.environ.get("ND82_TREE", ROOT)).resolve()
sys.path.insert(0, str(TREE / "bench"))
import session_scale as bench  # noqa: E402

PREVIEW = '<!DOCTYPE html><output data-testid="message">Preview</output>'
FORM_STEP = '        ex.goto("/form")\n        ex.expect_text(message,"Pending")'
CHECKS = """        ex.record_browser_context()
        ex.goto("/preview")
        ex.expect_text(message,"Preview",claim_id="visible",assertion_id="a.preview")
        ex.goto("/form")
        ex.expect_text(message,"Pending",claim_id="visible",assertion_id="a.loaded")
        ex.expect_text(message,"Pending",claim_id="visible",assertion_id="a.pending")"""


def prepare(size):
    assert size in ("small", "large")
    if size == "large":
        buttons = "".join(f"<button>Dish {i}</button>" for i in range(1000))
        bench.FORM = bench.FORM.replace("<label>", buttons + "<label>").replace(
            'querySelector("button")', 'querySelector("label + button")'
        )
    # A cached node can never show Saved. Only its replacement can.
    marker = 'if(response.ok) document.querySelector("output").textContent="Saved";'
    assert bench.FORM.count(marker) == 1 and "if(!event.isTrusted) return;" in bench.FORM
    bench.FORM = bench.FORM.replace(
        marker,
        """if(response.ok){
          const before=document.querySelector("output");
          const after=before.cloneNode(false);
          after.textContent="Saved";
          before.replaceWith(after);
        }""",
    )
    assert bench.TEST.count(FORM_STEP) == 1
    bench.TEST = bench.TEST.replace(FORM_STEP, CHECKS)
    rules = bench.PLAN["x-testence-ui"]
    for key, text in (("a.preview", "Preview"), ("a.loaded", "Pending"), ("a.pending", "Pending")):
        bench.PLAN["assertions"].append(
            dict(id=key, claim_id="visible", oracle="ui", expected=text)
        )
        rules[key] = dict(check="expect_text", target="testid='message'")
    rules["a.visible"].update(transition_from="a.pending", context_from="a.pending")
    original = bench.TargetApp.do_GET
    previews = set()

    def get(handler):
        if handler.path != "/preview":
            return original(handler)
        with handler.lock:
            key = handler.headers.get("Cookie", "").removeprefix("session=")
            if key not in handler.sessions or key in previews:
                handler.send(403)
                return
            previews.add(key)
            handler.send(200, PREVIEW, "text/html")

    bench.TargetApp.do_GET = get
    return previews


def observer(path, mode):
    # Check each preview response before it becomes inaccessible on navigation.
    # Retain the original form check after cleanup and verify both navigation counts.
    check = (ROOT / "bench/session_form.py").read_text(encoding="utf-8")
    line = "        captures.append((page, response))"
    assert check.count(line) == 1
    check = check.replace("    captures = []", "    captures = []\n    previews = []").replace(
        line,
        """        if not previews:
            previews.append(form_status([(page, response)],ex.engine.base_url+"/preview",
                                        os.environ["PREVIEW_SHA256"]))
            assert previews == ["ok"]
        else:
            captures.append((page, response))""",
    )
    bench.START_PROBE += "\n" + check
    os.environ.update(
        BENCH_FORM_SHA256=hashlib.sha256(bench.FORM.encode()).hexdigest(),
        PREVIEW_SHA256=hashlib.sha256(PREVIEW.encode()).hexdigest(),
        LAB52_DIR=str(path),
        NODE_OPTIONS=os.environ.get("NODE_OPTIONS", "")
        + f' --require="{(LAB / "ND-LAB-52/launch.cjs").as_posix()}"',
    )
    if mode == "probe":
        os.environ.update(
            LAB44_DIR=str(path),
            LAB44_METER=(HERE / "meter82.cjs").as_posix(),
            ORIGINAL_METER=(LAB / "ND-LAB-44/meter.cjs").as_posix(),
        )
        for script in (LAB / "ND-LAB-44/probe.py", HERE.parent / "ND-LAB-75/observe.py"):
            bench.START_PROBE += "\n" + script.read_text(encoding="utf-8")
    else:
        assert mode == "stock"


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    assert bench.ROOT == TREE
    out = Path(sys.argv[1]).resolve()
    size, mode = sys.argv[2:]
    previews = prepare(size)
    observer(out, mode)
    sys.argv = [
        __file__,
        "--out",
        str(out),
        "--cases",
        "32",
        "--channel",
        "chromium-headless-shell",
        "--offset-ms",
        "0",
    ]
    bench.main()
    assert len(previews) == 32 and previews == bench.TargetApp.sessions
    bench.write(
        out / "integrity.json",
        dict(
            form=os.environ["BENCH_FORM_SHA256"],
            preview=os.environ["PREVIEW_SHA256"],
            previews=len(previews),
        ),
    )
