"""Paired orders on the original and strict plan readers."""

import json
import os
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-72"))
from measure import PAIRS, cycle  # noqa: E402

REVS = {"old": "3981635", "new": cycle.trial.ROOT}


def compare(root):
    cycle.scoped.PAIRS = PAIRS
    cycle.scoped.REVS = REVS
    cycle.scoped.compare(root, script=__file__)
    from report import scan

    times = json.loads((root / "times.json").read_bytes())
    ref = None
    changes = []
    for i in range(PAIRS):
        rows = []
        for rev in REVS:
            name = f"p{i}-{rev}"
            identity, data = scan(root, name, False)
            if ref is None:
                ref = identity
            assert ref == identity
            rows.append(dict(data["row"], process=times[name] * 1000))
        a, b = rows
        changes.append({k: round(b[k] - a[k], 3) for k in a})
        print(i, changes[-1])
    print("median", {k: round(median(r[k] for r in changes), 3) for k in changes[0]})
    (root / "summary.json").write_text(json.dumps(dict(identity=ref, changes=changes)))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    REVS["old"] = folder.parent / "3981635"
    if len(sys.argv) == 2:
        folder.mkdir()
        compare(folder)
    else:
        rev, name, n, fault = sys.argv[2:]
        cycle.trial.prepare = cycle.prepare
        cycle.trial.cell(folder, REVS[rev], name, int(n), fault)
