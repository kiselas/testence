"""Cross-check submit time, network timing and independent saves for both directions."""

import runpy
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

import gaps
from submit import LONG, SHIFT, digest, page

previous = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ND-LAB-37/compare.py"))
delays = previous["delays"]
phases = delays.phases


def verify(cases, starts, docs, network, timers, size, reverse):
    assert len(cases) == 48
    offsets = {}
    for case, step, doc, post, sample in zip(
        cases, starts, docs, network[1::2], timers, strict=True
    ):
        name = case["case"]
        assert name == sample["name"] == post["name"] == doc["name"]
        assert step["intent"] == f"open http://127.0.0.1:{sample['port']}/edit/{name}"
        resources = sample["resources"]
        for r in resources:
            assert type(r["here"]) is bool and r["kind"] in ("xmlhttprequest", "fetch", "beacon")
            assert 0 < r["start"] <= r["end"]
        matches = [r for r in resources if r["here"]]
        assert len(matches) == 1
        fetch = matches[0]
        assert fetch["kind"] == "fetch"
        assert fetch["start"] <= fetch["request"] <= fetch["headers"] <= fetch["end"]
        # Compare requestStart to sendStart, not sendEnd. Resource Timing is rounded.
        error = abs((fetch["headers"] - fetch["request"]) - (post["headers"] - post["send"]))
        assert error <= 0.25, (name, error)
        pause = 0
        if size == 2:
            assert type(doc["html_bytes"]) is int and doc["html_bytes"] == len(LONG)
            assert doc["html_hash"] == digest(page(reverse))
            stamp = sample["stamp"]
            assert stamp["trusted"] is True
            assert type(stamp["pause"]) is int and stamp["pause"] == (case["arm"] ^ reverse) * SHIFT
            assert 0 < stamp["start"] <= stamp["end"] <= fetch["start"]
            pause = stamp["end"] - stamp["start"]
            assert pause >= stamp["pause"] - 0.25
        else:
            assert sample.get("stamp") is None
        xhr = [r for r in resources if r["kind"] == "xmlhttprequest"]
        active = [r for r in xhr if r["start"] <= fetch["request"] < r["end"]]
        during = [r for r in xhr if fetch["request"] < r["start"] < fetch["headers"]]
        offsets[name] = dict(
            timer=pause,
            error=error,
            xhr=len(xhr),
            extra=len(resources) - len(xhr) - 1,
            active=len(active),
            during=len(during),
            begins=[r["start"] - fetch["request"] for r in during],
            ends=[fetch["headers"] - r["end"] for r in during],
            longest=max((r["end"] - r["start"] for r in xhr), default=0),
            remaining=max((r["end"] - fetch["request"] for r in active), default=0),
        )
    return offsets


def inspect(path, reverse, size):
    cases = phases.lines(path / "cycles.jsonl")
    starts = [
        e
        for e in phases.lines(path / "source/run.jsonl")
        if e["kind"] == "step.start" and e["step"] == "s1"
    ]
    docs = [r for r in phases.read(path / "server.json") if r["kind"] == "doc"]
    network = phases.read(path / "network.json")
    timers = phases.read(path / "timer.json")

    def check(samples):
        return verify(cases, starts, docs, network, samples, size, reverse)

    result = check(timers)
    changes = ["omit", "duplicate", "other", "port", "xhr", "redirect", "flag", "clock"]
    if size == 2:
        changes += ["trusted", "shift", "early", "late"]
    for change in changes:
        rows = deepcopy(timers)
        first = rows[0]
        fetch = next(r for r in first["resources"] if r["here"])
        if change == "omit":
            first["resources"].remove(fetch)
        elif change == "duplicate":
            first["resources"].append(fetch)
        elif change == "other":
            first["name"] = rows[1]["name"]
        elif change == "port":
            first["port"] = "0"
        elif change == "xhr":
            fetch["kind"] = "xmlhttprequest"
        elif change == "redirect":
            fetch["here"] = False
        elif change == "flag":
            fetch["here"] = 1
        elif change == "clock":
            fetch["headers"] += 1
            fetch["end"] += 1
        else:
            i = next(i for i, t in enumerate(rows) if t["stamp"]["pause"])
            stamp = rows[i]["stamp"]
            if change == "trusted":
                stamp["trusted"] = 1
            elif change == "shift":
                stamp["pause"] = 0
            elif change == "early":
                stamp["end"] = stamp["start"]
            else:
                stamp["end"] = next(r for r in rows[i]["resources"] if r["here"])["start"] + 1
        try:
            check(rows)
        except AssertionError:
            continue
        raise AssertionError("accepted " + change)
    print(
        path.name,
        "timer rejected",
        len(changes),
        "max error",
        max(r["error"] for r in result.values()),
    )
    return result


def report(rows, tag):
    print(
        "sample",
        tag,
        len(rows),
        "long",
        sum(r["wait"] >= 300 for r in rows),
        "xhr",
        sum(r["xhr"] for r in rows),
        "other",
        sum(r["extra"] for r in rows),
    )
    for k in ("timer", "gap", "wait", "saved", "cycle", "longest", "remaining"):
        values = [r[k] for r in rows]
        print(
            tag, k, delays.summary(values), "min/max", round(min(values), 3), round(max(values), 3)
        )
    for busy in [False, True]:
        group = [r for r in rows if bool(r["active"]) == busy]
        if group:
            print(
                "overlap",
                tag,
                busy,
                len(group),
                "long",
                sum(r["wait"] >= 300 for r in group),
                "median",
                round(median(r["wait"] for r in group), 3),
            )
    for field in ("begins", "ends"):
        stamps = [t for r in rows for t in r[field]]
        if stamps:
            print(
                "during",
                tag,
                field,
                len(stamps),
                round(min(stamps), 3),
                round(median(stamps), 3),
                round(max(stamps), 3),
            )
    for slot in range(4):
        slot_rows = [r for r in rows if r["slot"] == slot]
        print(
            "position",
            tag,
            slot + 1,
            len(slot_rows),
            sum(r["wait"] >= 300 for r in slot_rows),
            "during",
            sum(bool(r["during"]) for r in slot_rows),
        )
    for reverse in [0, 1]:
        group = [r for r in rows if r["reverse"] == reverse]
        print(
            "order",
            tag,
            reverse,
            "sum",
            round(sum(r["cycle"] for r in group), 3),
            "long",
            sum(r["wait"] >= 300 for r in group),
            "active",
            sum(bool(r["active"]) for r in group),
        )


def analyze(root, mode, size):
    proof = None
    rows = []
    count = 0
    for reverse in (0, 1):
        path = root / mode / f"aa{size}-{reverse}Wire"
        times = previous["inspect"](path, reverse, "timer")
        gaps.review(
            phases.read(path / "python.json"), phases.read(path / "driver.json"), phases.align
        )
        samples = inspect(path, reverse, size)
        current, batch = delays.analyze(path, size, reverse)
        assert proof is None or proof == current
        proof = current
        assert len(batch) == 40
        for index, row in enumerate(batch):
            name = row["case"]
            row.update(times[name], **samples[name], reverse=reverse, slot=index % 4)
        rows.extend(batch)
        count += sum(len(ids) for _, _, ids in phases.read(path / "validated.json"))
    print("aligned", size, len(proof), count)
    delays.report(rows)
    if size == 2:
        for v in (0, 1):
            report([r for r in rows if r["variant"] == v], f"pause-{v * SHIFT}")
    else:
        report(rows, "large")
        long = [r for r in rows if r["wait"] >= 300]
        if long:
            report(long, "slow")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for mode, size in (("html", 2), ("base", 100)):
        analyze(Path(sys.argv[1]), mode, size)
