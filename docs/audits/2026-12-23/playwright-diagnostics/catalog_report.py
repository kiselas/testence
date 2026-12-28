"""Join the one-shot observer to the exact trio in each serial synthetic case."""

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

from catalog_clock import CASES, slots, valid
from click_compare import receipts

from testence.evidence import read_serial_ledger

PREFIX = "role='button' name='В шаблон' within=(css='.banquet-row:has(.banquet-source span:text-is("


def selections(events, run):
    if not __debug__:
        raise ValueError("Assertions required for lab checks")
    starts: dict[tuple[tuple[str, str, str], str], dict] = {}
    ends: dict[tuple[tuple[str, str, str], str], dict] = {}
    groups = defaultdict(list)
    for event in events:
        if event["kind"] not in ("step.start", "step.end"):
            continue
        assert event["run_id"] == run
        case = event["case_id"]
        key = (case, event["proof_id"], event["attempt_id"])
        step = event["step"]
        table = starts if event["kind"] == "step.start" else ends
        assert (key, step) not in table
        table[key, step] = event
        if table is starts:
            groups[key].append(step)
    assert starts.keys() == ends.keys()
    assert len(groups) == 24 and {k[0] for k in groups} == set(CASES) | {"banquets.ru.core-460"}
    for key, steps in groups.items():
        dishes = [s for s in steps if (starts[key, s].get("target") or "").startswith(PREFIX)]
        if key[0] not in CASES:
            assert not dishes
            continue
        number = CASES[key[0]]
        dashboard, opener, title, *trio = slots(number)
        assert dishes == trio
        assert starts[key, opener]["target"] == "role='button' name='Новый шаблон'"
        assert starts[key, title]["target"] == "label='Название шаблона'"
        assert len({starts[key, s]["target"] for s in trio}) == 3
        previous = 0
        for step in (dashboard, opener, title, *trio):
            start, end = starts[key, step], ends[key, step]
            assert previous < start["seq"] < end["seq"] and end["status"] == "ok"
            if step != dashboard:
                method = "fill" if step == title else "click"
                assert start["operation"]["method"] == end["operation"]["method"] == method
            previous = end["seq"]
        yield number, tuple(ends[key, s]["seq"] for s in trio)


def driver(root, events):
    net = {}
    for event in events:
        if event["kind"] == "net":
            case = event["case_id"]
            assert event["run_id"] == root.name and case not in net
            net[case] = [r for r in event["reads"] if r["path"].endswith("/catalog")]
    for case in CASES:
        assert net[case] and all(r["method"] == "GET" and r["status"] == 200 for r in net[case])
    phases, clicks = receipts(root, events)
    assert len(phases) == len(clicks) == 618
    by_seq = {e["seq"]: item for e, item in zip(clicks, phases, strict=True)}
    assert len(by_seq) == 618
    for number, seqs in selections(events, root.name):
        samples = [by_seq[s] for s in seqs]
        assert all(marks["input"] == 1 for _, marks in samples)
        yield number, seqs[-1], tuple(costs["seek"] / 1e6 for costs, _ in samples)


def join(data, run, groups):
    if not __debug__:
        raise ValueError("Assertions required for lab checks")
    assert set(data) == {"run", "rows", "pending", "errors"} and data["run"] == run
    assert data["errors"] == [] and type(data["pending"]) is int and data["pending"] == 0
    assert len(groups) == len(data["rows"]) == len(CASES)
    assert {number for number, _, _ in groups} == set(CASES.values())
    result = defaultdict(list)
    for row, (number, seq, seek) in zip(data["rows"], groups, strict=True):
        assert type(row) is list and len(row) == 9
        assert type(row[0]) is type(row[1]) is int and row[:2] == [seq, number]
        assert valid(row[2:])
        _, _, _, start, end, dom, title, down, hit = row
        result["resource_ms"].append(end - start)
        result["response_minus_input_ms"].append(end - title)
        result["dom_minus_response_ms"].append(dom - end)
        result["dom_minus_input_ms"].append(dom - title)
        result["down_minus_dom_ms"].append(down - dom)
        result["hit_minus_input_ms"].append(hit - title)
        bucket = "ready" if dom <= title else "later"
        result[bucket + "_first_seek_ms"].append(seek[0])
        result[bucket + "_paired_excess_ms"].append(seek[0] - (seek[1] + seek[2]) / 2)
    return result


def report(suite, root):
    events = list(read_serial_ledger(suite / "runs" / root.name))
    groups = list(driver(root, events))
    data = json.loads((root / "catalog-clock.json").read_bytes())
    for name, values in join(data, root.name, groups).items():
        print(name, len(values), round(median(values), 3))


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]))
