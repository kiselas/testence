"""Cross-check slow click positions in three independent panels on the same host."""

import json
import sys
from pathlib import Path
from statistics import median

from click79 import clicks

from elapsed77 import clock  # isort: skip


def panel(root, lab):
    out = []
    for size in ("small", "large"):
        folder = root / ("stock-" + size + ("-ab" if lab == 77 else ""))
        clocks = {}
        for i in range(4):
            for side in ("base", "candidate"):
                name = f"p{i}-{side}"
                out.extend(dict(r, size=size, side=side) for r in clicks(folder, name, False))
                if lab == 79:
                    clocks[name] = clock(folder / name)
        if clocks:
            (folder / "elapsed.json").write_text(json.dumps(clocks))
            print(size, "last worker cases", [x["attempts"] for x in clocks.values()])
            for key in ("before", "setup", "s45", "other", "rest", "gaps", "after", "pytest"):
                diffs = [
                    clocks[f"p{i}-candidate"][key] - clocks[f"p{i}-base"][key] for i in range(4)
                ]
                print(key, [round(d, 1) for d in diffs], round(median(diffs), 1))
    assert len(out) == 512
    for first in (True, False):
        part = [r for r in out if r["first"] == first]
        assert len(part) == (64 if first else 448)
        slow = [r for r in part if r["click"] >= 100]
        print(
            lab, "first", first, len(part), "slow", len(slow), "max", max(r["click"] for r in part)
        )
        for r in slow:
            print(lab, r["size"], r["name"], r["worker"], r["number"], r["click"])


if __name__ == "__main__":
    assert __debug__
    for path in sys.argv[1:]:
        root = Path(path).resolve()
        panel(root, int(root.name.removeprefix("nd-lab")))
