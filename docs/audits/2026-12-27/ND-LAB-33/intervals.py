"""Join every planned read to its complete command interval, including extra polls."""

import sys
from copy import deepcopy
from pathlib import Path
from statistics import median, quantiles

from pairs import KEYS, checks, cycle

phases = checks.phases
FIELDS = ("wall", "outside", "pipe", "node", "cdp", "gc", "extra")


def verify(reads):
    expected = []
    live = reads["live"]
    reverse = reads["reverse"]
    for stage in ["save"] if live else ["ready", "changed", "navigated"]:
        for direction, i, first in cycle.schedule(True):
            for arm in (first, 1 - first):
                expected.append((f"{'ok' if live else stage}-{direction}-{i}-{arm}", stage, i, arm))
    if live:
        for fault in ("wrong-ui", "neighbor"):
            for arm in (0, 1):
                expected.append((f"{fault}-0-1-{arm}", fault, 1, arm))
    end = 0
    for (name, row), plan in zip(reads["cases"].items(), expected, strict=True):
        assert (name, row["stage"], row["i"], row["arm"]) == plan
        v = plan[-1] ^ reverse
        assert row["version"] == v and row["key"] == KEYS[v]
        for k, r in zip(range(30), row["reads"], strict=True):
            assert end < r["start"] < r["end"] and r["target"] == f"#preview{k}"
            end = r["end"]
            assert type(r["dispatches"]) is int and r["dispatches"] > 0


def challenge(data):
    for fault in ("skip", "swap", "other", "stale", "bool"):
        changed = deepcopy(data)
        c = next(iter(changed["cases"].values()))
        reads = c["reads"]
        if fault == "skip":
            reads.pop()
        elif fault == "swap":
            c["key"] = KEYS[1 - c["version"]]
        elif fault == "other":
            reads[29]["target"] = "#preview0"
        elif fault == "stale":
            reads[4]["start"] = reads[3]["start"]
        else:
            reads[3]["dispatches"] = True
        try:
            verify(changed)
        except (ValueError, AssertionError):
            continue
        raise AssertionError(f"accepted {fault}")


def analyze(path):
    data, py, node = [
        phases.read(path / name) for name in ("reads.json", "python.json", "driver.json")
    ]
    verify(data)
    challenge(data)
    phases.controls(path)
    cases = data["cases"]
    index = {(case, step, kind): stamp for case, step, kind, stamp, _ in py["steps"]}
    by_case = {}
    if data["live"]:
        steps = phases.analyze(path)
        cycles = phases.lines(path / "cycles.jsonl")
        by_case = {r["case"]: r for r in cycles}
        assert list(cases) == list(by_case) and len(steps) == 48 * 35
        log = phases.lines(path / "source/run.jsonl")
        checks.receipts.inspect_receipts(cycles, log)
        checks.challenge_last(path, cycles, log, 30)
        for name, c in cases.items():
            row = by_case[name]
            assert c["arm"] == row["arm"] and c["version"] == row["variant"]
            assert row["n"] == data["size"]
    marks = []
    for name, c in cases.items():
        for k, r in enumerate(c["reads"], 4):
            step = f"s{k}"
            if index:
                assert (
                    index[name, step, "step.start"]
                    <= r["start"]
                    < r["end"]
                    <= index[name, step, "step.end"]
                )
            for kind, key in (("step.start", "start"), ("step.end", "end")):
                marks.append([name, step, kind, r[key], r[key]])
    # Construct only timing ranges for the existing interval calculator.
    # py["steps"] and all assertion ledgers remain separate and unchanged.
    timers = list(phases.intervals(dict(py, steps=marks), node))
    ids = [r[0] for r in py["calls"]]
    position = {key: i for i, key in enumerate(ids)}
    used = set()
    assert len(timers) == 30 * len(cases)
    for t in timers:
        r = cases[t["case"]]["reads"][int(t["step"][1:]) - 4]
        assert t["calls"] == r["dispatches"]
        first = position[t["first"]]
        for key, method, *_ in py["calls"][first : first + t["calls"]]:
            assert key not in used and method == "waitForSelector"
            used.add(key)
        t["pipe"] = t["pre"] + t["post"]
        t["extra"] = t["calls"] - 1
    if not data["live"]:
        assert used == {r[0] for r in py["calls"] if r[1] == "waitForSelector"}
    result = []
    for j, (name, c) in enumerate(cases.items()):
        group = timers[j * 30 : (j + 1) * 30]
        assert [(t["case"], t["step"]) for t in group] == [(name, f"s{i}") for i in range(4, 34)]
        if c["i"] < 0 or c["stage"] in ("wrong-ui", "neighbor"):
            continue
        totals = {field: sum(t[field] for t in group) for field in FIELDS}
        assert (
            abs(totals["wall"] - sum(totals[k] for k in ("outside", "pipe", "node", "cdp"))) < 0.001
        )
        totals.update(
            mode=data["mode"],
            size=data["size"],
            reverse=data["reverse"],
            stage=c["stage"],
            v=c["version"],
            case=name,
        )
        if data["live"]:
            totals.update({k: by_case[name][k] for k in ("cycle", "checks")})
        result.append(totals)
        for t in group:
            if t["wall"] >= 300:
                print("slow", path.name, name, t["step"], *[round(t[k], 2) for k in FIELDS])
    assert len(result) == (40 if data["live"] else 120)
    print("verified", path.name, len(used), len(timers), "reads", len(result), "blocks")
    return result


def stats(xs):
    return [round(x, 3) for x in (median(xs), quantiles(xs, n=20, method="inclusive")[-1], sum(xs))]


def report(rows):
    for group in sorted({(r["mode"], r["size"], r["stage"]) for r in rows}):
        batch = [r for r in rows if (r["mode"], r["size"], r["stage"]) == group]
        a, b = [[r for r in batch if r["v"] == v] for v in (0, 1)]
        assert all(
            x["case"][:-1] == y["case"][:-1] and x["reverse"] == y["reverse"]
            for x, y in zip(a, b, strict=True)
        )
        for field in FIELDS + (("checks", "cycle") if group[-1] == "save" else ()):
            x = [r[field] for r in a]
            y = [r[field] for r in b]
            diff = [v - u for u, v in zip(x, y, strict=True)]
            print(
                "diff",
                *group,
                len(x),
                field,
                stats(x),
                stats(y),
                round(median(diff), 3),
                sum(d < 0 for d in diff),
                round(sum(diff), 2),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report([r for path in sys.argv[1:] for r in analyze(Path(path))])
