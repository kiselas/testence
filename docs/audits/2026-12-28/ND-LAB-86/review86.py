"""Only attribute time on a common clock, clipping overlapping driver calls."""

import json
import sys
from pathlib import Path
from statistics import median

import series86

sys.path.insert(0, str(series86.HERE.parent / "ND-LAB-83"))
import review83  # noqa: E402


def read(path):
    return json.loads(path.read_bytes())


def overlap(start, end, row):
    return max(0, min(end, row["end"]) - max(start, row["start"]))


def analyze(path):
    times = {}
    server = read(path / "server.json")
    for variant, send in server.items():
        doc = read(path / f"delivery-{variant}.json")
        entries, net = doc["entries"], doc["timing"]
        (click,) = [row for row in entries if row["op"] == "click"]
        (text,) = [row for row in entries if row["op"] == "text"]
        waits = [row for row in entries if row["op"] == "wait_for_response"]
        assert len(waits) <= 1
        assert send["start"] <= send["headers"] <= send["end"]
        assert all(row["start"] <= row["end"] for row in entries)
        assert 0 <= net["requestStart"] <= net["responseStart"] <= net["responseEnd"]
        values = {
            "server": (send["end"] - send["start"]) / 1e6,
            "write": (send["end"] - send["headers"]) / 1e6,
            "ttfb": net["responseStart"] - net["requestStart"],
            "body": net["responseEnd"] - net["responseStart"],
            "send_to_text_start": (text["start"] - send["end"]) / 1e6,
            "text": (text["end"] - text["start"]) / 1e6,
            "send_to_text_end": (text["end"] - send["end"]) / 1e6,
            "click": (click["end"] - click["start"]) / 1e6,
            "inside_click": overlap(click["start"], click["end"], text) / 1e6,
            "click_to_body": (text["end"] - click["start"]) / 1e6,
            "click_to_ready": (max(click["end"], text["end"]) - click["start"]) / 1e6,
        }
        if waits:
            (wait,) = waits
            start, end = wait["start"], wait["end"]
            calls = [
                e for e in entries if e["op"] == "wait_for_timeout" and start <= e["start"] <= end
            ]
            assert all(e["end"] <= end and e["delay"] <= 10 for e in calls)
            values.update(
                wait=(end - start) / 1e6,
                click_to_wait_end=(end - click["start"]) / 1e6,
                click_end_to_wait=(start - click["end"]) / 1e6,
                inside_wait=overlap(start, end, text) / 1e6,
                after_text=(end - max(start, text["end"])) / 1e6,
                polls=len(calls),
                requested=sum(e["delay"] for e in calls),
                driver=sum(e["end"] - e["start"] for e in calls) / 1e6,
            )
        times[variant] = values
    return times


def summarize(root, count):
    reference = None
    samples = []
    for i in range(count):
        pair = []
        timings = []
        for arm in series86.ARMS:
            dest = root / f"p{i}-{arm}"
            stamp, timing, costs = review83.inspect(dest, "valid", True)
            assert len(costs) == 4
            if reference is None:
                reference = stamp
            assert reference == stamp
            timings.append(timing)
            pair.append(dict(wall=read(dest / "external.json") * 1000, rows=analyze(dest)))
        compared = review83.run.compare(*timings)["workload"]
        assert set(compared["differences"]) <= {"polling"}
        assert not compared["before"]["issues"] and not compared["after"]["issues"]
        samples.append(pair)
    for index, arm in enumerate(series86.ARMS):
        for helper in (False, True):
            rows = [
                v
                for pair in samples
                for k, v in pair[index]["rows"].items()
                if (k == "helper") == helper
            ]
            keys = sorted(set().union(*(row.keys() for row in rows)))
            print(arm, "helper" if helper else "other", len(rows), sum("wait" in r for r in rows))
            for key in keys:
                data = [r[key] for r in rows if key in r]
                print(key, *[round(v, 3) for v in (min(data), median(data), max(data))])
    deltas = [b["wall"] - a["wall"] for a, b in samples]
    print("external", *[round(v, 3) for v in (median(deltas), *deltas)])
    (root / "report.json").write_text(json.dumps(samples))


if __name__ == "__main__":
    assert __debug__
    summarize(Path(sys.argv[1]), int(sys.argv[2]))
