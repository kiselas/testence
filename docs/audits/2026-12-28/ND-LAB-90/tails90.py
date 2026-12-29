"""Separate first and subsequent clicks on the same worker."""

import sys
from pathlib import Path
from statistics import median

import compare90

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-81"))
import trace81  # noqa: E402


def tails(root, count):
    first, later = [], []
    for i in range(count):
        folder = root / f"p{i}-check"
        compare90.validate(folder)
        rows = []
        for j in range(4):
            stem = f"gw{j}.json"
            calls = list(
                trace81.measure(
                    *(
                        trace81.read(folder / name)
                        for name in (f"python-{stem}", f"node-{stem}", f"node-{stem}.ticks")
                    )
                )
            )
            assert calls
            first.append(calls[0])
            later.extend(calls[1:])
            rows.extend(calls)
        assert len(rows) == 16
    for name, group in (("first", first), ("later", later)):
        print(name, len(group), "state>=100", sum(x["state"] >= 100 for x in group))
        for key in ("rpc", "outside", "state", "frame_gap"):
            values = [x[key] for x in group]
            print(key, round(median(values), 3), round(max(values), 3))
        longest = max(group, key=lambda x: x["rpc"])
        print(
            "longest", {k: round(longest[k], 3) for k in ("rpc", "outside", "state", "frame_gap")}
        )


if __name__ == "__main__":
    assert __debug__
    tails(Path(sys.argv[1]), int(sys.argv[2]))
