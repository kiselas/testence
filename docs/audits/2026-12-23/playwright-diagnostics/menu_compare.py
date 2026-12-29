"""Completed API resources and per-document repeats at the observed UI result."""

import math
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from statistics import median

from late_field_pairs import read

GROUPS = {
    "features",
    "me",
    "admin-list",
    "mine",
    "instance",
    "subscription",
    "stats",
    "other",
    "banquets",
}


def audit(row):
    data = row["network"]
    assert data["mount"] == row["mount"] and data["click"] == row["event"]
    assert 0 < data["mount"] <= data["click"] <= data["now"]
    assert set(data["methods"]) == {"GET"}
    count = data["methods"]["GET"]
    assert type(count) is int and 0 < len(data["records"]) <= count
    assert len(data["records"]) <= data["resources"] < 2000
    aliases = {}
    for key, category, status, *times in data["records"]:
        assert type(key) is int and 0 <= key <= len(aliases)
        assert aliases.setdefault(key, category) == category and category in GROUPS
        assert type(status) is int and status == 200
        assert len(times) == 4 and all(type(t) in (float, int) and math.isfinite(t) for t in times)
        assert 0 < times[0] <= times[1] <= times[2] <= times[3] <= data["now"]
    return data


def controls(row):
    audit(row)
    for i in range(7):
        sample = deepcopy(row)
        data = sample["network"]
        if i == 0:
            data["methods"]["POST"] = 1
        if i == 1:
            data["methods"]["GET"] = 1
        if i == 2:
            data["records"][0][2] = 500
        if i == 3:
            data["records"][0][4] = float("nan")
        if i == 4:
            data["records"][1][0] = 0
        if i == 5:
            data["records"][0][6] = data["now"] + 1
        if i == 6:
            data["click"] += 1
        try:
            audit(sample)
        except AssertionError:
            continue
        raise AssertionError("alteration accepted")
    print("alterations rejected", 7)


def describe(rows):
    by_group = defaultdict(list)
    repeated = Counter()
    observations = Counter()
    counts = Counter()
    for row in rows:
        data = audit(row)
        by_url = defaultdict(list)
        counts["started"] += data["methods"]["GET"]
        counts["available"] += len(data["records"])
        counts["gap"] += data["methods"]["GET"] > len(data["records"])
        for key, group, _, start, request, response, end in data["records"]:
            by_group[group].append(
                (response - request, end - start, end <= data["mount"], end <= data["click"])
            )
            by_url[key].append((start, request, response, end, group))
        for records in by_url.values():
            records.sort()
            for (_, sent, first, prev, group), (start, req, resp, end, _) in zip(
                records, records[1:], strict=False
            ):
                repeated[group] += 1
                observations["overlap" if start < prev else "serial"] += 1
                observations["requests overlap"] += max(sent, req) < min(first, resp)
                observations["request before mount"] += req <= data["mount"]
                observations["request before click"] += req <= data["click"]
                observations["before mount"] += start <= data["mount"]
                observations["before click"] += start <= data["click"]
                observations["complete before click"] += end <= data["click"]
    print("documents", len(rows), dict(counts))
    print("repeated same URL", dict(repeated), dict(observations))
    for group, entries in sorted(by_group.items()):
        ttfb, cost, pre, clicked = zip(*entries, strict=True)
        print(
            group,
            len(entries),
            "before mount/click",
            sum(pre),
            sum(clicked),
            "request to first byte median/p95/sum ms",
            round(median(ttfb), 1),
            round(sorted(ttfb)[math.ceil(0.95 * len(ttfb)) - 1], 1),
            round(sum(ttfb), 1),
            "resource sum",
            round(sum(cost), 1),
        )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        raise RuntimeError("Enable assertions and supply both roots")
    rows = [
        r
        for rev, root in enumerate(sys.argv[1:])
        for r in read(Path(root) / "field", rev, compare=True)
    ]
    assert len(rows) == 64 and all(
        r["read"] == ("frame" if r["side"] % 2 else "none") for r in rows
    )
    controls(rows[0])
    describe(rows)
    for built in (True, False):
        print("built", built)
        describe([r for r in rows if r["built"] is built])
