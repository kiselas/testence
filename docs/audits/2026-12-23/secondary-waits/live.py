"""Exercise the seven observed action-count differences on local synthetic pages."""

import argparse
import json
from pathlib import Path

from testence import timing
from testence.debug import debug
from testence.metrics import load_run

CASES = [(12, 2), (11, 2), (19, 6), (26, 7), (2, 0), (7, 0), (5, 2)]
SOURCE = """
import pytest
from testence.engine import Target


@pytest.mark.parametrize("clicks,fills", CASES)
def test_send(ex, clicks, fills):
    page = '''data:text/html,<input><button onclick="this.textContent=String(Number(this.textContent)+1)">0</button>'''
    button = Target("css", "button")
    field = Target("css", "input")
    ex.goto(page, intent="Open operator")
    ex.click(button)
    ex.expect_text(button, "1")
    main = ex.engine
    guest = main.sibling()
    try:
        guest.goto(page)
        guest.fill(field, "setup")
        for index in range(clicks):
            with ex.step("Use second device"):
                ex.engine = guest
                try:
                    if index < fills:
                        ex.fill(field, f"guest-{index}")
                        ex.expect_value(field, f"guest-{index}")
                    ex.click(button)
                    ex.expect_text(button, str(index + 1))
                finally:
                    ex.engine = main
            guest.reset_taps()
        ex.expect_text(button, "1")
    finally:
        guest.stop()
"""


def main(root, baseline):
    root.mkdir(exist_ok=False)
    (root / "testence.json").write_text(
        json.dumps({"project_id": "pair", "base_url": "http://127.0.0.1:1"})
    )
    (root / "test_pair.py").write_text(SOURCE.replace("CASES", repr(CASES)))
    result = debug(root, "test_pair.py", allow_multiple=True, browser_reuse=True)
    path = Path(result["run_dir"])
    print("run", path.name, flush=True)
    assert result["exit_code"] == 0, result["output_tail"]
    events = load_run(path)
    steps, waits = {}, {}
    for e in events:
        kind = e["kind"]
        if kind == "test.waits":
            assert e["test"] not in waits and "guest-" not in json.dumps(e)
            waits[e["test"]] = [e["by_op"].get(k, {}).get("n", 0) for k in ("click", "fill")]
        if kind == "step.end":
            op = e.get("operation", {})
            if op.get("method") in ("click", "fill"):
                assert e["status"] == "ok" and op["dispatch"] == "returned"
                steps.setdefault(e["test"], [0, 0])[int(op["method"] == "fill")] += 1
    assert len(steps) == 7 and steps.keys() == waits.keys()
    assert sorted(steps.values()) == sorted([n + 1, m] for n, m in CASES)
    assert waits == ({key: [1, 0] for key in steps} if baseline else steps)
    report = timing.load(path)
    summary = report["wait_outcomes"]["by_op"]
    actual = [summary.get(k, {}).get("ok", {}).get("n", 0) for k in ("click", "fill")]
    assert actual == ([7, 0] if baseline else [89, 19])
    print(json.dumps({"steps": [89, 19], "timing": actual, "wall_ms": report["wall_ms"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    main(args.root, args.baseline)
