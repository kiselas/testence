"""Verify the synthetic order proofs before comparing any Python or browser times."""

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from orders import FIELD, PAIRS, REVS, SCOPE, trial

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-63"))
import results as base  # noqa: E402

base.FIELD = FIELD
base.INTENTS[2] = base.INTENTS[5] = f"expect exact visible value at {FIELD}"
base.INTENTS[3] += SCOPE
base.INTENTS[4] += SCOPE


def overlap(a, b):
    return max(0, min(a[3], b[3]) - max(a[2], b[2]))


def stats(values):
    values = sorted(values)
    if not values:
        return {"n": 0}
    return dict(
        n=len(values),
        total=round(sum(values), 4),
        p50=round(median(values), 4),
        p95=round(values[math.ceil(0.95 * len(values)) - 1], 4),
        maximum=round(values[-1], 4),
    )


def clocks(path, rows, reuse, series, counter):
    accepted = set()
    for i in range(4):
        key = f"gw{i}"
        clock = base.read(path / f"clock-{key}.json")
        assert clock["worker"] == key
        counter["thresholds"].add(tuple(clock["threshold"]))
        spans = clock["spans"]
        assert all(t[3] >= t[2] for t in spans)
        tests, lookups, requests, collections = [
            sorted((r for r in spans if r[0] == kind), key=lambda r: r[2])
            for kind in ("test", "lookup", "request", "gc")
        ]
        assert all(a[3] <= b[2] for a, b in zip(tests, tests[1:]))
        assert len(lookups) == 10 * len(tests)
        for test in tests:
            n = test[1]
            assert n not in accepted and rows[n]["worker"] == key and rows[n]["number"] == n
            accepted.add(n)
            selected = [s for s in lookups if test[2] <= s[2] <= s[3] <= test[3]]
            assert [s[1] for s in selected] == ["testid"] * 2 + ["css"] + ["role"] * 4 + ["css"] + [
                "testid"
            ] * 2
            for index, s in enumerate(selected):
                group = "excluded"
                if index in (2, 7):
                    group = "single"
                if index in (3, 5):
                    group = "first"
                if index in (4, 6):
                    group = "second"
                hit = group == "second" and reuse
                assert s[5] is hit and s[4] == int(group in ("first", "second") and not hit)
                series[group].append((s[3] - s[2]) / 1e6)
                series["lookup"].append((s[3] - s[2]) / 1e6)
            ops = Counter(r[1] for r in requests if test[2] <= r[2] <= r[3] <= test[3])
            # Button fingerprint, initial field and every after poll.
            # The scoped textbox fingerprint uses inputValue (S8-461).
            assert ops["evalOnSelectorAll"] == 2 + rows[n]["reads"], (n, ops, rows[n])
            for method in ("newPage", "goto", "click", "fill", "inputValue", "body"):
                assert ops[method] == 1, (n, method, ops)
            series["test"].append((test[3] - test[2]) / 1e6)
        for s in requests:
            ms = (s[3] - s[2]) / 1e6
            series["request"].append(ms)
            series["rpc." + s[1]].append(ms)
            if ms >= 100:
                counter["slow"][s[1]] += 1
                if any(overlap(s, g) for g in collections):
                    counter["slow_gc"][s[1]] += 1
        for g in collections:
            ms = (g[3] - g[2]) / 1e6
            group = f"gc{g[1]}"
            series[group].append(ms)
            if g[2] >= tests[-1][3]:
                phase = "after"
                series[group + ".post_delay"].append((g[2] - tests[-1][3]) / 1e6)
            elif any(overlap(g, t) for t in tests):
                phase = "test"
            else:
                phase = "other"
            counter["gc"][group + "." + phase] += 1
            for which, track in (("request", requests), ("lookup", lookups)):
                for s in track:
                    elapsed = overlap(g, s)
                    if elapsed:
                        counter["overlap"][which + "." + s[1]] += 1
                        series[group + "." + which].append(elapsed / 1e6)
    assert accepted == set(range(trial.CASES))


def report(root):
    times = base.read(root / "times.json")
    assert len(times) == 4 * PAIRS
    baseline = None
    summary = {}
    for mode in ("plain", "clock"):
        series = {rev: defaultdict(list) for rev in REVS}
        counters = {
            rev: dict(
                gc=Counter(), slow=Counter(), slow_gc=Counter(), overlap=Counter(), thresholds=set()
            )
            for rev in REVS
        }
        differences = []
        for i in range(PAIRS):
            pair = []
            for rev in REVS:
                name = f"{mode}{i}-{rev}"
                path = root / name
                identity, metrics = base.cell(root, name, rev, remounted=True)
                if baseline is None:
                    baseline = identity
                assert baseline == identity
                rows = metrics.pop("rows")
                series[rev]["field"].extend(r["ms"] for r in rows)
                series[rev]["click"].extend(r["click"] for r in rows)
                series[rev]["combined"].extend(r["click"] + r["ms"] for r in rows)
                series[rev]["reads"].extend(r["reads"] for r in rows)
                if mode == "clock":
                    previous = sum(series[rev]["lookup"])
                    clocks(path, rows, rev == REVS[1], series[rev], counters[rev])
                    metrics["lookup"] = sum(series[rev]["lookup"]) - previous
                else:
                    assert not list(path.glob("clock*.json"))
                pair.append(dict(process=times[name] * 1000, **metrics))
            a, b = pair
            differences.append({k: round(b[k] - v, 4) for k, v in a.items()})
            print(mode, i, round(a["process"], 2), round(b["process"], 2), differences[-1])
        print(
            mode,
            "median delta",
            {k: round(median(d[k] for d in differences), 4) for k in differences[0]},
        )
        for rev in REVS:
            counters[rev]["thresholds"] = sorted(counters[rev]["thresholds"])
            if mode == "clock":
                assert len(counters[rev]["thresholds"]) == 1
        assert counters[REVS[0]]["thresholds"] == counters[REVS[1]]["thresholds"]
        summary[mode] = dict(
            differences=differences,
            counters=counters,
            metrics={
                rev: {k: stats(values) for k, values in data.items()}
                for rev, data in series.items()
            },
        )
    (root / "summary.json").write_text(json.dumps(dict(identity=baseline, **summary), indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report(Path(sys.argv[1]))
