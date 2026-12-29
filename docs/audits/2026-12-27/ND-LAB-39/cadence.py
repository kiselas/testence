"""Join the mixed schedule to full traces and the original single-size evidence."""

import runpy
import sys
from bisect import bisect_left
from copy import deepcopy
from pathlib import Path

from history import rows
from mixed import HERE, browser, phases, schedule

lab = runpy.run_path(str(HERE.parent / "ND-LAB-38/check.py"))
delays = lab["delays"]
receipt = delays.previous["previous"]["receipt"]


def check_ids(py, diagnostics):
    calls = py["calls"]
    starts = [r[2] for r in calls]
    assert len(diagnostics) == 48
    for (name, keys), step in zip(diagnostics, py["steps"][69::70], strict=True):
        assert name == step[0] and step[1:3] == ["s35", "step.end"]
        i = bisect_left(starts, step[4])
        assert all(type(k) is int for k in keys)
        assert keys == [r[0] for r in calls[i : i + 2]]


def commands(path):
    py, node = [phases.read(path / name) for name in ("python.json", "driver.json")]
    lab["gaps"].review(py, node, phases.align)
    ids = phases.read(path / "diagnostics.json")
    check_ids(py, ids)
    for fault in ("omit", "switch", "next", "type", "name"):
        copy = deepcopy(ids)
        if fault == "omit":
            copy.pop(2)
        elif fault == "switch":
            copy[2][1].reverse()
        elif fault == "next":
            copy[2][1] = copy[3][1]
        elif fault == "type":
            copy[2][1][0] = float(copy[2][1][0])
        else:
            copy[2][0] = copy[3][0]
        try:
            check_ids(py, copy)
        except AssertionError:
            continue
        raise AssertionError("accepted " + fault)
    print("diagnostics verified", len(ids) * 2, "rejected 5 changes")


def compare(root, pattern, reverse, source):
    path = root / pattern / "base" / f"aa100-{reverse}Wire"
    sizes = schedule(pattern, reverse)
    cases = phases.lines(path / "cycles.jsonl")
    assert len(cases) == len(sizes)
    browser.review.review(path, balanced=True, sizes=sizes)
    for bad in (sizes[:-1], sizes + (2,), sizes[:7] + (102 - sizes[7],) + sizes[8:]):
        for verifier in (
            lambda: browser.review.review(path, balanced=True, sizes=bad),
            lambda: receipt(path, bad, reverse),
        ):
            try:
                verifier()
            except (AssertionError, ValueError):
                continue
            raise AssertionError("accepted wrong size schedule")
    print("rejected 6 changes of schedule")
    commands(path)
    navigation = lab["previous"]["inspect"](path, reverse, "mixed")
    timing = lab["inspect"](path, reverse, sizes)
    proof, batch = delays.analyze(path, sizes, reverse)
    by_name = {r["case"]: n for r, n in zip(cases, sizes, strict=True)}
    assert len(by_name) == 48
    for event, small, large in zip(proof, source[2], source[100], strict=True):
        assert small["test"] == large["test"] == event["test"]
        expected = small if by_name[event["test"]] == 2 else large
        assert event == expected, (event["test"], event["seq"], event["kind"])
    print("matched", pattern, reverse, len(proof), "records")
    original = list(rows(path))
    assert len(batch) == len(original) == 40
    positions = {2: 2, 100: 2}  # Two warmups of each size.
    for i, (r, item) in enumerate(zip(batch, original, strict=True)):
        name = r["case"]
        assert name == item["case"] and r["wait"] == item["wait"] and r["n"] == sizes[4 + i]
        positions[r["n"]] += 1
        r.update(
            navigation[name],
            **timing[name],
            pattern=pattern,
            reverse=reverse,
            slot=item["slot"],
            own=(positions[r["n"]] - 1) % 4 + 1,
        )
    assert positions == {2: 22, 100: 22}
    return batch


def report(tag, batch):
    print("sample", tag, len(batch))
    for label in ("cycle", "goto", "checks", "wait", "saved"):
        print(tag, label, delays.summary([r[label] for r in batch]))
    for n in (2, 100):
        group = [r for r in batch if r["n"] == n]
        print(
            tag,
            n,
            "cycles",
            len(group),
            delays.summary([r["cycle"] for r in group]),
            "wait",
            delays.summary([r["wait"] for r in group]),
            "max",
            round(max(r["wait"] for r in group), 3),
        )
        for field in ("slot", "own", "streak"):
            classes = sorted({r[field] for r in group})
            print(
                tag,
                n,
                field,
                [
                    (
                        k,
                        sum(r[field] == k for r in group),
                        sum(r[field] == k and r["wait"] >= 300 for r in group),
                    )
                    for k in classes
                ],
            )
    for overall, within in ((True, True), (True, False), (False, True), (False, False)):
        part = [
            r
            for r in batch
            if r["n"] == 100 and (r["slot"] == 4) == overall and (r["own"] == 4) == within
        ]
        print(tag, "large", overall, within, len(part), sum(r["wait"] >= 300 for r in part))


def analyze(root, patterns):
    old = root.parent / "nd-lab38"
    source = {}
    for n, mode in ((2, "html"), (100, "base")):
        for reverse in (0, 1):
            path = old / mode / f"aa{n}-{reverse}Wire"
            browser.review.review(path, balanced=True)
            data, _ = receipt(path, n, reverse)
            assert source.setdefault(n, data) == data
    groups = {}
    for pattern in patterns:
        group = []
        windows = []
        for reverse in (0, 1):
            batch = compare(root, pattern, reverse, source)
            py = phases.read(root / pattern / "base" / f"aa100-{reverse}Wire" / "python.json")
            begin, finish = py["steps"][4 * 70], py["steps"][44 * 70]
            assert begin[:3] == [batch[0]["case"], "s1", "step.start"]
            assert finish[:3] == ["wrong-ui-0-1-0", "s1", "step.start"]
            window = finish[3] - begin[3]
            session = py["calls"][-1][4] - py["calls"][0][2]
            assert 0 < window < session
            windows.append((window, session))
            last = schedule(pattern, reverse)[3]
            run = 1
            for row in batch:
                run = run + 1 if last == row["n"] else 1
                last = row["n"]
                row["streak"] = run
            print(
                "series",
                pattern,
                reverse,
                round(sum(r["cycle"] for r in batch), 2),
                "slow",
                [
                    (i + 5, r["n"], round(r["wait"]))
                    for i, r in enumerate(batch)
                    if r["wait"] >= 300
                ],
            )
            group.extend(batch)
        assert len({(r["case"], r["n"]) for r in group}) == len(group) == 80
        print("wall ms", pattern, [round(sum(column), 2) for column in zip(*windows, strict=True)])
        report(pattern, group)
        groups[pattern] = {(r["case"], r["n"]): r for r in group}
    report("all", [r for group in groups.values() for r in group.values()])
    a = groups["alternate"]
    for pattern, b in groups.items():
        if pattern == "alternate":
            continue
        assert a.keys() == b.keys()
        for size in (2, 100, None):
            for field in ("cycle", "wait", "goto", "saved"):
                keys = [k for k in a if size is None or k[1] == size]
                diff = [a[k][field] - b[k][field] for k in keys]
                print(
                    "alternate minus",
                    pattern,
                    size,
                    field,
                    delays.summary(diff),
                    "wins",
                    sum(d < 0 for d in diff),
                    "delta %",
                    round(100 * sum(diff) / sum(b[k][field] for k in keys), 2),
                )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]), sys.argv[2:])
