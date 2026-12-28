"""Estimate reuse of the child or the row alone without exporting selector strings."""

import sys
from collections import Counter, OrderedDict
from pathlib import Path

from inventory import candidate
from selector_cost import LIMIT, inventory

from testence.evidence import read_serial_ledger


def parts(root):
    counts = Counter()
    opened = {}
    recent = {key: OrderedDict() for key in ("child", "owner", "whole")}
    for e in read_serial_ledger(root):
        if e["kind"] in ("test.start", "test.end"):
            assert not opened
            for seen in recent.values():
                seen.clear()
        if e["kind"] not in ("step.start", "step.end"):
            continue
        key = (e["proof_id"], e["step"])
        if e["kind"] == "step.start":
            assert key not in opened
            opened[key] = e.get("target") or ""
            continue
        target = opened.pop(key)
        kind = target.partition("=")[0]
        if (
            e["status"] != "ok"
            or e.get("fingerprint_kept")
            or kind not in ("role", "label")
            or " nth=" in target
            or not candidate(target, kind)
        ):
            continue
        child, _, owner = target.partition(" within=(")
        assert child and owner
        counts[kind] += 1
        for part, value in (("child", child), ("owner", owner), ("whole", target)):
            seen = recent[part]
            if value in seen:
                counts[kind + "." + part] += 1
                seen.move_to_end(value)
            else:
                if len(seen) == LIMIT:
                    seen.popitem(last=False)
                seen[value] = None
    assert not opened
    check = inventory(root)
    for k in ("role", "label"):
        assert counts[k] == check[k + ".within"]
    print("parts", dict(counts))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parts(Path(sys.argv[1]))
