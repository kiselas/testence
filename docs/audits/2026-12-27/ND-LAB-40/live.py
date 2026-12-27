"""Pair the two formatters inside unchanged, fully checked save cycles."""

import sys
from pathlib import Path
from unittest.mock import patch

from describe import Target, before, direct
from lengths import mixed

import cadence  # isort: skip

lab = cadence.lab
delays = cadence.delays


def measure(root, n, reverse):
    cycle = mixed.cycle
    original = cycle.run

    def choose(context, direction, i, arm, fault):
        assert context[-1] == n
        with patch.object(Target, "describe", (before, direct)[arm ^ reverse]):
            return original(context, direction, i, arm, fault)

    with (
        patch.object(cycle, "run", choose),
        patch.object(mixed, "schedule", return_value=(n,) * 48),
    ):
        mixed.run(root, f"ab{n}", reverse)


def check(root, n):
    control = root.parent / "nd-lab38" / ("html" if n == 2 else "base") / f"aa{n}-0Wire"
    proof, _ = cadence.receipt(control, n, 0)
    rows = []
    for reverse in (0, 1):
        path = root / f"ab{n}" / "base" / f"aa100-{reverse}Wire"
        cadence.commands(path)
        lab["previous"]["inspect"](path, reverse, "live")
        lab["inspect"](path, reverse, (n,) * 48)
        current, batch = delays.analyze(path, n, reverse)
        assert current == proof and len(batch) == 40
        print("verified", n, reverse, len(proof), "records")
        rows.extend(batch)
    print("live", n)
    delays.report(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        for n in (2, 100):
            check(root, n)
    else:
        n, reverse = map(int, sys.argv[2:])
        assert n in (2, 100) and reverse in (0, 1)
        measure(root, n, reverse)
