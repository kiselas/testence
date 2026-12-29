"""Keep the DOM, coordinates and submitted units fixed while changing form ownership."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-19"))
import first_byte  # noqa: E402

wire = first_byte.sender.wire
latency = wire.latency
lab = latency.lab

FOCUS = b"""<script>
window.focusLog=[];
for (const name of ["input", "click"]) {
    document.addEventListener(name, e => {
        focusLog.push([name, e.target.id || e.target.tagName, document.activeElement === e.target]);
    }, true);
}
</script>"""

SHAPE = """() => {
    const controls = [...document.querySelectorAll("fieldset input, fieldset select")];
    const named = controls.filter(el => el.name);
    const owner = el => el.form === document.querySelector("form");
    const geometry = controls.map(el => {
        const r = el.getBoundingClientRect();
        return [r.x + scrollX, r.y + scrollY, r.width, r.height];
    });
    return {focusLog, geometry: JSON.stringify(geometry), named: named.map(el => el.name),
            owned: controls.filter(owner).length, free: controls.filter(el=>!el.form).length,
            bound: named.every(owner), count:controls.length};
}"""


def variant(page, n, detached):
    assert page.count(b"<form>") == 1
    page = page.replace(b"<form>", b'<form id="owner">')
    tag = b' form="other"' if detached else b' form="owner"'
    result, count = re.subn(rb"<(input|select)(?! id=)", rb"<\1" + tag, page)
    assert count == n * 6 and result.count(b'name="unit') == n
    assert b'id="other"' not in result
    assert len(result) == len(page) + len(tag) * count
    return result


def verify(row, detached):
    n, i = row["n"], row["i"]
    key = f"unit{(0, n // 2, n - 1)[i % 3]}"
    assert row["focusLog"] == [["input", key, True], ["click", "BUTTON", True]]
    assert row["bound"] and row["named"] == [f"unit{k}" for k in range(n)]
    assert row["count"] == 7 * n
    assert row["owned"] == (n if detached else 7 * n)
    assert row["free"] == (6 * n if detached else 0)
    geometry = json.loads(row["geometry"])
    assert len(geometry) == 7 * n and all(w > 0 and h > 0 for x, y, w, h in geometry)


def measure(root, mode):
    render = lab.form
    detached = mode == "detached"

    def markup(n, pos, fault):
        page = render(n, pos, fault)
        before, after = (variant(page, n, change) for change in (False, True))
        assert before.replace(b' form="owner"', b' form="other"') == after
        return after if detached else before

    # Collect shape in the existing post-cycle read, after the timing snapshot.
    times = "() => ({...(" + latency.TIMES + ")(), ...(" + SHAPE + ")()})"
    with (
        patch.object(lab, "form", markup),
        patch.object(latency, "MONITOR", latency.MONITOR + FOCUS),
        patch.object(latency, "TIMES", times),
    ):
        first_byte.measure(root)

    rows = wire.lines(root / "first.jsonl")
    assert len(rows) == 52
    for row in rows:
        verify(row, detached)
    print(mode, "shape, focus and ownership OK", len(rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sys.argv[2] in ("attached", "detached")
    measure(Path(sys.argv[1]).resolve(), sys.argv[2])
