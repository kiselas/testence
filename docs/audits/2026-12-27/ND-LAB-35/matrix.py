"""Reconcile both experiment directions and check every validated command ID."""

import runpy
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

from lookup import LAB, controls

phases = controls.checks.phases
previous = runpy.run_path(str(LAB / "report.py"))


def verify(rows, ids):
    assert len(rows) == len(ids) == 48 * 34
    seen = set()
    for r, (case, step, keys) in zip(rows, ids, strict=True):
        assert r["case"] == case and r["step"] == step
        assert type(keys) is list and all(type(k) is int and k not in seen for k in keys)
        assert r["keys"] == keys
        seen.update(keys)
    return len(seen)


def reconcile(path, selected):
    py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
    index = {r[0]: i for i, r in enumerate(py["calls"])}
    expected = []
    slots = {}
    steps = list(phases.intervals(py, node))
    phases.wire(steps, py, node, phases.lines(path / "cycles.jsonl"))
    posts = {}
    for step in steps:
        name = step["case"]
        n = int(step["step"][1:])
        if n == 35:
            posts[name] = dict(wait=step["wait"], server=step["server"], line=step["line"])
        if n > 1:
            i = index[step["first"]]
            keys = [r[0] for r in py["calls"][i : i + step["calls"]]]
            expected.append(dict(case=name, step=step["step"], keys=keys))
        parts = slots.setdefault(name, dict(goto=0, fill=0, updated=0, preview=0, click=0, saved=0))
        slot = {1: "goto", 2: "fill", 3: "updated", 34: "click", 35: "saved"}.get(n, "preview")
        parts[slot] += step["wall"]
    ids = phases.read(path / "validated.json")
    total = verify(expected, ids)
    for fault in ("omit", "reuse", "move", "foreign", "type"):
        changed = deepcopy(ids)
        if fault == "omit":
            del changed[32]
        elif fault == "reuse":
            changed[31][2][-1] = changed[30][2][-1]
        elif fault == "move":
            changed[32], changed[33] = changed[33], changed[32]
        elif fault == "foreign":
            changed[33][0] = ids[34][0]
        else:
            changed[33][2][0] = float(changed[33][2][0])
        try:
            verify(expected, changed)
        except AssertionError:
            continue
        raise AssertionError("accepted " + fault)
    for row in selected:
        times = slots[row["case"]]
        times["rest"] = row["cycle"] - sum(times.values())
        assert min(times.values()) >= 0
        row.update(times, **posts[row["case"]])
    print("wire", path.name, total, "IDs aligned, rejected 5 mutations")


def report(rows):
    previous["report"](rows)
    a, b = ([r for r in rows if r["variant"] == v] for v in (0, 1))
    for k in ("goto", "fill", "updated", "preview", "click", "saved", "rest"):
        diff = [y[k] - x[k] for x, y in zip(a, b, strict=True)]
        print("parts", k, round(sum(diff), 2), round(median(diff), 2))


def compare(root, size):
    proof = None
    combined = []
    for mode in ("aa", "ab"):
        rows = []
        for reverse in (0, 1):
            path = root / f"{mode}{size}-{reverse}Wire"
            current, measured = previous["analyze"](path, size, reverse, False)
            if proof is not None:
                assert current == proof
            proof = current
            reconcile(path, measured)
            rows.extend(measured)
        assert len(rows) == 80
        print("combined", size, mode)
        report(rows)
        combined.extend(rows)
    for subset in (combined, [r for r in combined if r["saved"] >= 300]):
        if subset:
            print(
                "post",
                size,
                len(subset),
                "steps at least 300 ms" if subset is not combined else "all",
                {
                    key: controls.checks.summary([r[key] for r in subset])
                    for key in ("saved", "wait", "server", "line")
                },
            )
    print("identical", size, len(proof), "records, 4 series")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for size in (2, 100):
        compare(Path(sys.argv[1]), size)
