"""Audit only the seven known NextDish ID differences. Does not grant equivalence."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from testence.comparison import compare_runs
from testence.metrics import load_run

PREFIX = "menu-admin.ru.core-"
FIELDS = (
    "043.stored",
    "053.stored",
    "054.stored",
    "060.stored",
    "061.stored",
    "063.stored",
    "063.published",
)


def exact(data):
    return json.dumps(data, sort_keys=True, allow_nan=False)


def extract(path):
    results = {}
    for event in load_run(path):
        if event["kind"] != "assertion":
            continue
        key = event["assertion_id"].removeprefix(PREFIX)
        if key in FIELDS:
            assert (
                event["assertion_id"] == PREFIX + key
                and event["claim_id"] == PREFIX + key.split(".")[0]
            )
            assert event["outcome"] == "passed" and event["oracle_kind"] == "api"
            assert exact(event["expected"]) == exact(event["actual"])
            assert key not in results
            results[key] = event["expected"]
    assert set(results) == set(FIELDS)
    return results


def identifiers(old, new):
    ids = []
    for field in FIELDS:
        left, right = old[field], new[field]
        if field.startswith(("043", "063")):
            key = "prices" if field.startswith("043") else "items"
            assert set(left) == set(right) == {key}
            assert len(left[key]) == len(right[key]) == 1
            a, b = left[key][0], right[key][0]
            assert len(a) == len(b) == 2 and exact(a[1]) == exact(b[1])
            ids.append((a[0], b[0]))
        elif field.startswith(("053", "054")):
            assert set(left) == set(right) == {"categories"}
            a, b = left["categories"], right["categories"]
            assert (
                a.keys() == b.keys() and len(a) == len(set(a.values())) == len(set(b.values())) == 3
            )
            (changed,) = [k for k in a if exact(a[k]) != exact(b[k])]
            ids.append((a[changed], b[changed]))
        else:
            assert set(left) == set(right) == {"tags"}
            a, b = left["tags"], right["tags"]
            assert len(a) == len(b) == 2
            (common,) = a.keys() & b.keys()
            (first,) = a.keys() - b.keys()
            (second,) = b.keys() - a.keys()
            assert exact(a[common]) == exact(b[common]) and exact(a[first]) == exact(b[second])
            assert first.isdecimal() and second.isdecimal()
            ids.append((int(first), int(second)))
    assert all(type(i) is int and i > 0 for pair in ids for i in pair)
    assert all(a != b for a, b in ids)
    assert ids[-1] == ids[-2], "owner and published IDs diverged"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("profile", type=Path)
    args = parser.parse_args()
    report = compare_runs(args.baseline, args.profile)
    assert report["counts"] == {"expected_changed": len(FIELDS)}
    assert {c["assertion_id"] for r in report["changes"] for c in r["assertions"]} == {
        PREFIX + f for f in FIELDS
    }
    old, new = map(extract, (args.baseline, args.profile))
    identifiers(old, new)
    print("7 changed API expectations, ID only, including linked owner and public records")
    for kind in ("price", "category", "tag", "public ID"):
        bad = deepcopy(new)
        if kind == "price":
            bad["043.stored"]["prices"][0][1] = "wrong"
        elif kind == "category":
            data = bad["053.stored"]["categories"]
            data["wrong"] = data.pop(next(iter(data)))
        elif kind == "tag":
            data = bad["061.stored"]["tags"]
            data[next(iter(data))].append("extra")
        else:
            bad["063.published"]["items"][0][0] += 1
        try:
            identifiers(old, bad)
        except (AssertionError, ValueError):
            continue
        raise RuntimeError(f"missed changed {kind}")
    print("Rejected 4 collateral changes. Original differences retained.")


if __name__ == "__main__":
    main()
