"""Shift only the synthetic submit handler. Keep FormData, fetch and the UI checks intact."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-37"))
from document import LONG, SHORT, digest, measure, witness  # noqa: E402

cycle = witness.controls.cycle
MARK = b"const res=await fetch(location.pathname"
SHIFT = 270
OBSERVE = """() => ({
    name: location.pathname.slice(6),
    port: location.port,
    stamp: window.submitStamp,
    resources: performance.getEntriesByType("resource")
        .filter(r => ["fetch", "xmlhttprequest", "beacon"].includes(r.initiatorType))
        .map(r => ({
            here: r.name === location.href, kind: r.initiatorType, start: r.startTime,
            request: r.requestStart, headers: r.responseStart, end: r.responseEnd
        }))
})"""


def page(reverse):
    assert SHORT.count(MARK) == 1
    change = f"""
          const pause = (Number(location.pathname.slice(-1)) ^ {reverse}) * {SHIFT};
          const start = performance.now();
          if (pause) await new Promise(resolve => setTimeout(resolve, pause));
          window.submitStamp = {{pause, start, end: performance.now(), trusted: e.isTrusted}};
          """
    edited = SHORT.replace(MARK, change.encode() + MARK)
    gap = len(LONG) - len(edited) - 7
    assert gap > 0
    return edited + b"<!--" + b" " * gap + b"-->"


def run(root, reverse, size):
    data = page(reverse)
    assert len(data) == len(LONG)
    original = cycle.run
    timings = []
    mode = "html" if size == 2 else "base"

    def document(payload, event):
        assert payload == SHORT and event["kind"] == "doc"
        event.update(html_bytes=len(data), html_hash=digest(data))
        return data

    def observed(context, direction, i, arm, fault):
        result = original(context, direction, i, arm, fault)
        sample = context[0].native_page().evaluate(OBSERVE)
        assert sample["name"] == result["case"]
        timings.append(sample)
        return result

    with patch.object(cycle, "run", observed):
        measure(root, mode, size, reverse, document if size == 2 else None)
    assert len(timings) == 48
    with (root / mode / f"aa{size}-{reverse}Wire" / "timer.json").open(
        "x", encoding="utf-8"
    ) as file:
        json.dump(timings, file)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root, reverse, size = sys.argv[1:]
    assert reverse in ("0", "1")
    assert size in ("2", "100")
    run(Path(root).resolve(), int(reverse), int(size))
