"""Separate, run-specific explanation of exact differences. Never change a verdict."""

import argparse
import copy
from datetime import date, timedelta
from pathlib import Path

from review_nextdish import CASES, snapshot

from testence.metrics import load_run

CASE = "training-admin.ru.core-266"
FORMATS = ("xlsx", "csv", "pdf")
CHANGES = {"seed", "unchanged", "live"} | {
    fmt + part for fmt in FORMATS for part in ("row", "pending", "ready", "download")
}


def check_reports(events):
    obs = {
        e["assertion_id"].removeprefix(CASE + "."): e
        for e in events
        if e["kind"] == "assertion" and e["case_id"] == CASE
    }
    expected = {name: e["expected"] for name, e in obs.items()}
    for name in ("seed", "unchanged", "live", *(fmt + "download" for fmt in FORMATS)):
        assert expected[name] == obs[name]["actual"]
    assert expected["seed"] == expected["unchanged"]
    assert set(expected["seed"]) == {"rows"} and set(expected["live"]) == {"ids", "ready"}
    ids = expected["live"]["ids"]
    assert len(set(ids)) == len(ids) == 3 and ids == sorted(ids)
    assert all(type(i) is int and i > 0 for i in ids)
    assert expected["live"]["ready"] is True
    for fmt, num in zip(FORMATS, ids, strict=True):
        label = f"#{num} · {fmt.upper()}"
        assert expected[fmt + "download"]["name"] == f"training-report-{num}.{fmt}"
        for suffix, text in (("row", label), ("pending", "В очереди"), ("ready", "Готов")):
            item = obs[fmt + suffix]
            child = "strong" if suffix == "row" else ".status-pill"
            css = f""".report-columns > div:last-child li:has(strong:text-is("{label}")) {child}"""
            target = f"css='{css}'"
            assert item["expected"] == dict(target=target, text=text, exact=True)
            assert item["actual"] == dict(target=target, matched=True)
    return expected


def diagnose(left, right):
    a, b = snapshot(left), snapshot(right)
    changed = set()
    for case in CASES:
        contract, old, _ = a[case]
        other, new, _ = b[case]
        assert contract == other and old.keys() == new.keys()
        for key in old:
            assert old[key][:-1] == new[key][:-1]
            if old[key][-1] != new[key][-1]:
                changed.add(key)
    assert changed == {CASE + "." + k for k in CHANGES}
    x, y = check_reports(left), check_reports(right)
    assert set(x["live"]["ids"]).isdisjoint(y["live"]["ids"])
    for fmt in FORMATS:
        key = fmt + "download"
        assert {**x[key], "name": y[key]["name"]} == y[key]
    # The two local fixtures were created on consecutive dates.
    old_rows = x["seed"]["rows"]
    new_rows = y["seed"]["rows"]
    assert len(old_rows) == len(new_rows) == 5
    mapped = copy.deepcopy(old_rows)
    for field in ("profile", "cohort", "position", "venue"):
        ids = {}
        for src, dst in zip(mapped, new_rows, strict=True):
            prev, now = src[field], dst[field]
            assert type(prev) is type(now) is int and min(prev, now) > 0
            assert ids.setdefault(prev, now) == now
            src[field] = now
        assert len(set(ids.values())) == len(ids)
    for row in mapped:
        for field in ("submitted", "completed"):
            if row[field] is not None:
                row[field] = (date.fromisoformat(row[field]) + timedelta(days=1)).isoformat()
    assert mapped == new_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    runs = parser.parse_args().runs

    def selected(n, status):
        events = load_run(runs / f"nd058-{n}")
        assert events[-1]["run_status"] == status and not events[-1].get("integrity_errors")
        return [e for e in events if e.get("case_id") in CASES]

    left, right = selected(214, "failed"), selected(219, "passed")
    diagnose(left, right)
    print("55 outcomes and bindings agree. Exact expectations differ for 15 assertions.")
    for suffix in (
        "csvready",
        "pdfdownload",
        "live",
        "seed",
        "unchanged",
        "wrong day",
        "merged profiles",
    ):
        bad = copy.deepcopy(right)
        if suffix in ("wrong day", "merged profiles"):
            for entry in bad:
                if entry["kind"] == "assertion" and entry["assertion_id"] in (
                    CASE + ".seed",
                    CASE + ".unchanged",
                ):
                    for field in ("actual", "expected"):
                        rows = entry[field]["rows"]
                        if suffix == "wrong day":
                            rows[0]["submitted"] = "2000-01-01"
                        else:
                            rows[0]["profile"] = rows[1]["profile"]
        else:
            corrupt_report(bad, suffix)
        try:
            diagnose(left, bad)
        except AssertionError:
            print("rejected", suffix)
        else:
            raise AssertionError(suffix)


def corrupt_report(bad, suffix):
    item = next(
        e for e in bad if e["kind"] == "assertion" and e["assertion_id"] == CASE + "." + suffix
    )
    if suffix == "csvready":
        item["expected"]["text"] = "Pending"
    elif suffix == "pdfdownload":
        item["expected"]["name"] = "training-report-0.pdf"
    elif suffix == "live":
        item["actual"]["ids"].reverse()
    else:
        item["expected"]["rows"][0]["submitted"] = "2000-01-01"


if __name__ == "__main__":
    main()
