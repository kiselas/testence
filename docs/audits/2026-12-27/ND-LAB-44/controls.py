"""Only diagnostic receipts are mutated, never the UI plan or the saved run."""

import sys
from copy import deepcopy
from pathlib import Path

from analyze import details, read


def check(path):
    py, source = (read(path / f"{side}-gw2.json") for side in ("python", "node"))
    rows = details(py, source, "frames")
    assert rows and rows[0]["ready"] > 0
    for r in rows:
        assert abs(r["wire"] - r["pre"] - r["rpc"] - r["post"]) < 1e-5
        assert abs(r["rpc"] - r["driver"] - r["ready"] - r["other"]) < 1e-5

    def reject(name, change):
        data = deepcopy(source)
        change(data)
        try:
            details(py, data, "frames")
        except (ValueError, AssertionError):
            print("rejected", name)
            return
        raise AssertionError(name)

    def remove(tag):
        def mutate(data):
            seq = data["cdp"]
            rpc = next(r for r in data["calls"] if r[1] == "click")
            seq.remove(next(r for r in seq if r[4] == tag and rpc[2] <= r[2] < rpc[3]))

        return mutate

    for tag in ("checkElementStates", "mousePressed", "mouseReleased"):
        reject(tag, remove(tag))
    reject("wrong RPC", lambda d: d["calls"][0].__setitem__(0, -1))
    reject("missing fetch", lambda d: d["network"].pop())
    reject("missing event", lambda d: d["frames"].pop())
    for i, bad in enumerate((0, False, False, -1, 0, [])):
        reject(("click marker", i), lambda d, i=i, bad=bad: d["frames"][0].__setitem__(i, bad))
    reject("late frame", lambda d: d["frames"][0][-1].append(d["frames"][0][4] + 1))
    reject("extra pending callbacks", lambda d: d["frames"][0][-1].extend([d["frames"][0][4]] * 2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    check(Path(sys.argv[1]))
