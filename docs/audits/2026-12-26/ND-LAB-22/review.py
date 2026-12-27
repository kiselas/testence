"""Check the exact matrix and challenge attribution and UI evidence on copies."""

import sys
from copy import deepcopy
from itertools import groupby
from pathlib import Path
from statistics import median
from unittest.mock import patch

import cycle


def check_content(rows, log):
    by_case = groupby(log, key=lambda e: e["test"])
    for row, (case, group) in zip(rows, by_case, strict=True):
        assert case == row["case"]
        events = list(group)
        assert len({(e["case_id"], e["proof_id"], e["attempt_id"]) for e in events}) == 1
        value = f"box {row['direction']} {row['i'] + 1} {row['fault']}"
        field = f"{row['key']} {value}"
        ui = [("unit", field)] + [(f"preview{i}", f"{i} {value}") for i in range(cycle.COUNT)]
        ui.append(("result", f"Сохранено {field}"))
        assertions = [e for e in events if e["kind"] == "assertion"]
        steps = {e["step"]: e for e in events if e["kind"] == "step.end"}
        starts = {e["step"]: e for e in events if e["kind"] == "step.start"}
        assert starts[f"s{cycle.COUNT + 4}"]["target"] == "role='button' name='Сохранить'"
        assert steps[f"s{cycle.COUNT + 4}"]["fingerprint"]["role"] == "button"
        for e, (slot, text) in zip(assertions[: cycle.COUNT + 2], ui, strict=True):
            start, end = starts[e["step"]], steps[e["step"]]
            assert start["seq"] < e["seq"] < end["seq"]
            target = f"css='#{slot}'"
            assert start["target"] == target
            assert e["expected"] == {"target": target, "text": text, "exact": True}
            if e["outcome"] == "passed":
                assert e["actual"] == {"target": target, "matched": True}
                assert end["fingerprint"]["id"] == slot and end["fingerprint"]["text"] == text
            else:
                assert e["actual"]["error"] and end["operation"]["dispatch"] == "raised"
        reads = [e for e in events if e["kind"] == "oracle"]
        if row["fault"] == "wrong-ui":
            assert not reads
            continue
        (read,) = reads
        bound = assertions[-1]
        assert steps[f"s{cycle.COUNT + 5}"]["seq"] < read["seq"] < bound["seq"]
        assert read["oracle_kind"] == "api" and read["observation"]["attempts"] == 1
        assert read["observation"]["outcome"] == bound["outcome"]
        seed = {f"unit{k}": "шт" for k in range(row["n"])}
        expected = {**seed, row["key"]: value}
        lost = row["fault"] == "neighbor"
        actual = {**seed, "unit0": value} if lost else expected
        assert read["ok"] is (not lost)
        assert (
            read["expected"]
            == bound["expected"]
            == {"description": "all units", "fields": expected}
        )
        assert read["actual"] == bound["actual"] == actual


def phases(rows, log):
    steps = {(e["test"], e["step"]): e["duration_ms"] for e in log if e["kind"] == "step.end"}
    selected = [r for r in rows if r["fault"] == "ok" and r["i"] >= 0]
    totals = [[], []]
    for row in selected:
        times = [steps[row["case"], f"s{i}"] for i in range(1, cycle.COUNT + 6)]
        groups = [*times[:3], sum(times[3:-2]), *times[-2:], row["cycle"] - sum(times)]
        totals[row["arm"]].append(groups)
    print(
        f"s{cycle.COUNT + 5} >=200 ms (position, arm, ms)",
        [
            (i + 1, r["arm"], steps[r["case"], f"s{cycle.COUNT + 5}"])
            for i, r in enumerate(rows[:44])
            if steps[r["case"], f"s{cycle.COUNT + 5}"] >= 200
        ],
    )
    print("summed ms: goto, fill, updated, preview, click, saved, outside steps")
    for arm, group in enumerate(totals):
        print(arm, [round(sum(column), 2) for column in zip(*group, strict=True)])


def review(path, balanced=False, *, sizes=None):
    rows = cycle.lines(path / "cycles.jsonl")
    wanted = []
    size = rows[0]["n"]
    assert size in (2, 100)
    if balanced:
        wanted.extend([(0, -1, 1, "ok"), (0, -1, 0, "ok"), (1, -1, 0, "ok"), (1, -1, 1, "ok")])
        for k in range(4):
            assert sorted(r["arm"] for r in rows[4 + k : 44 : 4]) == [0] * 5 + [1] * 5
    for direction in (0, 1):
        for i in range(0 if balanced else -1, 10):
            first = ((0, 1, 1, 0)[i % 4] if balanced else i % 2) ^ direction
            wanted.extend((direction, i, arm, "ok") for arm in (first, 1 - first))
    wanted.extend((0, 1, arm, fault) for fault in ("wrong-ui", "neighbor") for arm in (0, 1))
    if sizes is None:
        sizes = (size,) * len(rows)
    for row, (direction, i, arm, fault), size in zip(rows, wanted, sizes, strict=True):
        assert type(size) is int and size in (2, 100)
        assert row["case"] == f"{fault}-{direction}-{i}-{arm}"
        assert (row["direction"], row["i"], row["arm"], row["fault"]) == (direction, i, arm, fault)
        assert row["n"] == size and row["key"] == f"unit{i % size}"
    cycle.verify(path, rows)
    log = cycle.lines(path / "source/run.jsonl")
    check_content(rows, log)
    phases(rows, log)
    case = "ok-0-0-1"
    for fault in (
        "source",
        "line",
        "drop-ui",
        "api",
        "skip-click",
        "skip-read",
        "stale",
        "duplicate",
        "wrong-target",
        "wrong-text",
        "changed-proof",
        "skip-oracle",
        "changed-read",
    ):
        events = deepcopy(log)
        selected = [e for e in events if e["test"] == case]
        checks = [e for e in selected if e["kind"] == "assertion"]
        preview = checks[1]
        if fault == "source":
            preview["source"] = "other/" + preview["source"]
        elif fault == "line":
            preview["source"] = checks[0]["source"]
        elif fault == "drop-ui":
            events.remove(preview)
        elif fault == "api":
            preview["oracle_kind"] = "api"
        elif fault == "skip-click":
            events = [
                e
                for e in events
                if not (e["test"] == case and e.get("step") == f"s{cycle.COUNT + 4}")
            ]
        elif fault == "skip-read":
            events.remove(checks[-1])
        elif fault == "stale":
            next(e for e in selected if e["kind"] == "step.end" and e["step"] == "s2")[
                "fingerprint"
            ]["id"] = "wrong"
        elif fault == "wrong-target":
            preview["actual"]["target"] = "css='#preview1'"
        elif fault == "wrong-text":
            preview["expected"]["text"] = "Pending"
        elif fault == "changed-proof":
            preview["proof_id"] += "-other"
        elif fault == "skip-oracle":
            events.remove(next(e for e in selected if e["kind"] == "oracle"))
        elif fault == "changed-read":
            checks[-1]["actual"]["unit0"] = "шт"
        else:
            events.insert(events.index(preview), deepcopy(preview))
        with patch.object(cycle, "lines", return_value=events), patch("builtins.print"):
            try:
                cycle.verify(path, rows)
                check_content(rows, events)
            except (AssertionError, ValueError):
                continue
        raise AssertionError(f"accepted {fault}")
    print(path.name, "rejected 13 mutations")
    return [r for r in rows if r["fault"] == "ok" and r["i"] >= 0]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    balanced = sys.argv[1] == "--balanced"
    names = sys.argv[2:] if balanced else sys.argv[1:]
    rows = [r for name in names for r in review(Path(name), balanced)]
    assert rows
    for name in ("checks", "cycle"):
        a, b = [[r[name] for r in rows if r["arm"] == arm] for arm in (0, 1)]
        diff = [y - x for x, y in zip(a, b, strict=True)]
        print(
            name,
            len(diff),
            "paired median ms",
            round(median(diff), 3),
            "total delta ms",
            round(sum(diff), 3),
            "delta %",
            round(100 * sum(diff) / sum(a), 3),
            "faster",
            sum(v < 0 for v in diff),
        )
