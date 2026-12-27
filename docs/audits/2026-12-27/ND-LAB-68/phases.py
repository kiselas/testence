"""Cross-check every recorded action before accounting for read and proof costs."""

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from statistics import mean, median

from probe import sequence
from stats import p95


def ms(pair):
    return (pair[1] - pair[0]) / 1e6


def spans(path, records):
    with zipfile.ZipFile(path / "trace.zip") as archive:
        events = [json.loads(line) for line in archive.read("trace.trace").splitlines()]
    before = [e for e in events if e["type"] == "before"]
    after = {e["callId"]: e for e in events if e["type"] == "after"}
    assert len(before) == len(after)
    assert all("error" not in e for e in after.values())
    snapshots = Counter(e["type"] for e in events)["frame-snapshot"]
    calls = iter(before)

    def consume(method):
        entry = next(calls)
        assert method == entry["method"]
        done = after[entry["callId"]]
        span = done["endTime"] - entry["startTime"]
        assert span >= 0
        if method == "getAttribute":
            assert entry["params"]["name"] == "data-scan"
        return span

    consume("newPage")
    consume("setContent")
    consume("evaluateExpression")
    for record in records:
        consume("evaluateExpression")
        for wait in record["waits"]:
            consume("getAttribute")
            if record["timer"] == "driver":
                wait.append(consume("waitForTimeout"))
        record["final_driver"] = consume("getAttribute")
        record["fp_driver"] = consume("evalOnSelectorAll")
        consume("evaluateExpression")
    consume("evaluateExpression")
    assert next(calls, None) is None
    return snapshots


def metrics(row):
    read = row["reads"]
    last = read[-1]
    waits = row["waits"]
    pre = (read[0][0] - row["start"]) / 1e6
    final = ms(last)
    after = (row["end"] - last[1]) / 1e6
    write = sum(ms(v) for v in row["writes"][1:])
    fp = ms(row["fp"])
    lag = (row["end"] - row["start"]) / 1e6 - row["actual"]
    upper = lag + (row["start"] - row["before"]) / 1e6
    assert 0 <= after - write - fp < after and pre > 0
    data = dict(
        pre=pre,
        final=final,
        after=after,
        fp=fp,
        write=write,
        other=after - write - fp,
        elapsed=row["elapsed"],
        lag=lag,
        upper=upper,
        last_start=lag - after - final,
        reply=lag - after,
        reply_upper=upper - after,
        reads=len(read),
        pauses=len(waits),
    )
    if "fp_driver" in row:
        for key in ("fp", "final"):
            span = row[key + "_driver"]
            data[key + "_driver"] = span
            data[key + "_outside"] = data[key] - span
    return data


def run(root):
    all_rows = []
    for seed in range(229, 233):
        for trace in ("on", "off"):
            folder = root / f"{seed}-{trace}"
            data = json.loads((folder / "observed.json").read_bytes())
            records = data["records"]
            assert data["turns"] > 0
            assert [(r["i"], r["timer"], r["delay"]) for r in records] == list(sequence(seed, 50))
            if trace == "on":
                assert spans(folder, records) > 0
            else:
                assert not (folder / "trace.zip").exists()
            for row in records:
                if row["i"] < 0:
                    continue
                label = "ready" if not row["delay"] else "short" if row["delay"] < 300 else "long"
                all_rows.append(
                    dict(
                        seed=seed,
                        trace=trace,
                        timer=row["timer"],
                        label=label,
                        i=row["i"],
                        waits=row["waits"],
                        **metrics(row),
                    )
                )

    report = {}
    for label, n in (("ready", 40), ("short", 200), ("long", 20)):
        for trace in ("on", "off"):
            groups = []
            for timer in ("driver", "loop"):
                group = [
                    r
                    for r in all_rows
                    if (r["trace"], r["timer"], r["label"]) == (trace, timer, label)
                ]
                assert len(group) == n
                groups.append(group)
                waits = [w for r in group for w in r["waits"]]
                keys = group[0].keys() - {"seed", "trace", "timer", "label", "i", "waits"}
                stats = {
                    k: [round(median(r[k] for r in group), 3), p95([r[k] for r in group])]
                    for k in sorted(keys)
                }
                stats["total_reads"] = sum(r["reads"] for r in group)
                stats["total_elapsed"] = round(sum(r["elapsed"] for r in group), 3)
                if waits:
                    stats["pause_mean"] = round(mean(ms(w) for w in waits), 3)
                    stats["early"] = sum(ms(w) < w[2] for w in waits)
                    if trace == "on" and timer == "driver":
                        stats["pause_driver"] = round(mean(w[3] for w in waits), 3)
                elif label != "ready":
                    raise AssertionError("no pauses")
                key = f"{label}-{trace}-{timer}"
                report[key] = stats
                print(key, stats)
            diff = [
                b["lag"] - a["lag"]
                for a, b in zip(*groups, strict=True)
                if (a["seed"], a["i"]) == (b["seed"], b["i"])
            ]
            assert len(diff) == n
            print("paired", round(median(diff), 3), round(mean(diff), 3), sum(v < 0 for v in diff))
    (root / "result.json").write_text(json.dumps(report, indent=2))
    (root / "cases.json").write_text(json.dumps(all_rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(Path(sys.argv[1]))
