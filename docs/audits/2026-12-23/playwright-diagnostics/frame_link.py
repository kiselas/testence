"""Restricted to the two lab menu links in the top-level, light DOM document."""

import json
import sys
from pathlib import Path
from statistics import median

import late_link as ll

LINKS = {'a[href="#banquets"]', 'a[href="/banquets"]'}
READY = """selector => {
  const count = document.querySelectorAll(selector).length;
  if (count > 1) throw Error("frame probe strict mode violation: ambiguous menu link");
  return count === 1;
}"""


def wait_link(locator, css, limit):
    if css not in LINKS or limit <= 0:
        raise ValueError("Unexpected menu or deadline")
    # Never keep an element handle. The subsequent ordinary locator click must
    # still resolve the target and perform all of its own actionability checks.
    result = locator.page.wait_for_function(READY, arg=css, polling="raf", timeout=limit)
    result.dispose()


def run(root, reverse):
    root.mkdir()
    path = root / "index.html"
    path.write_text(ll.HTML, encoding="utf-8")
    engine = ll.PlaywrightCdpEngine(
        headed=False, debug_port=0, timeout_ms=1300, browser_channel="chromium"
    )
    rows = []
    try:
        engine.start()
        page = engine._require_page()
        with ll.EvidenceWriter(root, run_id="steps", worker="", project_id="synthetic") as w:
            delays = (0, 60, 150, 240, 340, 570)
            for i in range(-1, 4):
                modes = ll.CONTROLS if i < 0 else delays[i:] + delays[:i]
                for mode in reversed(modes) if reverse else modes:
                    for side in ((i % 2) ^ reverse, (1 - i % 2) ^ reverse):
                        row = ll.measure(
                            engine, w, page, path.as_uri(), mode, i, bool(side), probe=wait_link
                        )
                        rows.append(row)
    finally:
        engine.stop()
    (root / "samples.json").write_text(json.dumps(rows), encoding="utf-8")
    ll.validate(root / "steps/run.jsonl", rows)
    return rows


def main(root):
    root.mkdir()
    a = run(root / "a", False)
    b = run(root / "b", True)
    assert len(a) == len(b) == 60
    for mode in (0, 60, 150, 240, 340, 570):
        arms = [
            [r for r in a + b if r["mode"] == mode and r["preflight"] == s] for s in (False, True)
        ]
        assert all(len(arm) == 8 for arm in arms)
        print(
            mode,
            "cycle and lag ms",
            *[round(median(r[k] for r in arm), 1) for k in ("total_ms", "lag_ms") for arm in arms],
            "totals",
            *[round(sum(r["total_ms"] for r in arm), 1) for arm in arms],
        )
    print("verified", len(a + b), "controls", sum(r["index"] < 0 for r in a + b))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve())
