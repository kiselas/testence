"""One summary per worker attempt. Successful operations and verified assertions are separate."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from statistics import median

import series89 as lab

from testence.assurance import evaluate_attempt

IDENTITY = (
    "project_id",
    "run_id",
    "worker",
    "test",
    "case_id",
    "variant_id",
    "attempt_id",
    "proof_id",
    "plan_digest",
    "test_digest",
    "policy_digest",
)
ORDER = ("click", "expect_hidden", "expect_text")


def inspect(rows, fault, worker, run):
    selected = [e for e in rows if e["kind"] in ("test.start", "test.waits", "test.end")]
    assert [r["kind"] for r in selected] == ["test.start", "test.waits", "test.end"]
    header, waits, end = selected
    assert header["seq"] < waits["seq"] < end["seq"]
    assert header["worker"] == worker and header["run_id"] == run
    assert all(header[k] and header[k] == waits[k] == end[k] for k in IDENTITY)
    case = header["test"].split("[")[-1][:-1]
    assert case in lab.CASES
    state = evaluate_attempt(
        [e for e in rows if e.get("proof_id") == header["proof_id"] and e.get("test")], end
    )
    expected = {"goto": "ok", "wait_until_rendered(skipped)": "ok"}
    if fault:
        failed = dict(
            helper="click", delayed="expect_text", reference="expect_hidden", stable="expect_hidden"
        )[case]
        expected["settle"] = "ok"
        for op in ORDER:
            if op == failed:
                expected[op] = "failed"
                break
            expected[op] = "ok"
        assert end["status"] == "failed" and state["assurance"] == (
            "violated" if case == "delayed" else "inconclusive"
        )
    else:
        expected.update(dict.fromkeys(ORDER, "ok"))
        # A separate wait is recorded only while the captured response is pending.
        # Always verify the browser write and fresh read, and compare the actual
        # wait signature within each cohort rather than across unrelated delays.
        (write,) = [e for e in rows if e["kind"] == "persistence.write"]
        (stored,) = [e for e in rows if e.get("assertion_id") == "a.stored"]
        assert write["step"] == "s2" and write["status"] == 201
        assert stored["persistence"]["write_id"] == write["event_id"]
        (read,) = [e for e in rows if e["event_id"] == stored["persistence"]["read_id"]]
        assert read["kind"] == "api.request" and read["method"] == "GET" and read["status"] == 200
        if "wait_for_response" in waits["by_op"]:
            expected["wait_for_response"] = "ok"
        assert end["status"] == "passed" and state["assurance"] == "verified"
    observed = waits["by_op"]
    assert type(waits["ops"]) is int and waits["ops"] == len(expected)
    assert set(observed) == set(expected)
    for name, row in observed.items():
        assert type(row["n"]) is int and row["n"] == 1
        assert list(row["outcomes"]) == [expected[name]]
        outcome = row["outcomes"][expected[name]]
        assert type(outcome["n"]) is int and outcome["n"] == 1
        assert type(row["ms"]) in (int, float) and 0 <= row["ms"] == outcome["ms"]
    return case, expected, observed.get("expect_hidden", {}).get("ms")


def controls(rows, worker, run):
    index = next(i for i, e in enumerate(rows) if e["kind"] == "test.waits")
    for mode in (*IDENTITY, "missing", "duplicate", "late", "outcome", "boolean"):
        broken = deepcopy(rows)
        event = broken[index]
        if mode in IDENTITY:
            event[mode] = "foreign"
        elif mode == "missing":
            broken.pop(index)
        elif mode == "duplicate":
            broken.insert(index, event)
        elif mode == "late":
            broken.append(broken.pop(index))
        elif mode == "boolean":
            event["by_op"]["expect_hidden"]["n"] = True
        else:
            outcomes = event["by_op"]["expect_hidden"]["outcomes"]
            outcomes["failed"] = outcomes.pop("ok")
        try:
            inspect(broken, False, worker, run)
        except AssertionError:
            continue
        raise AssertionError(mode)


def main(root):
    total = 0
    failed = 0
    signatures = {}
    waits = {}
    for folder, groups in (
        ("pairs", dict(trace=4, late=2, early=2, load=2, fault=1)),
        ("second", dict(candidate=4, confirm=2, tasks=2, regular=2, fault=1)),
    ):
        for name, count in groups.items():
            for i in range(count):
                times = []
                for arm in lab.ARMS:
                    path = root / folder / name / f"p{i}-{arm}"
                    run = f"fresh-{path.name}"
                    cases = {}
                    for j in range(4):
                        worker = f"gw{j}"
                        with (path / "runs" / run / f"run-{worker}.jsonl").open(
                            encoding="utf-8"
                        ) as handle:
                            rows = [json.loads(line) for line in handle]
                        case, signature, ms = inspect(rows, name == "fault", worker, run)
                        if not total:
                            controls(rows, worker, run)
                        assert case not in cases
                        cases[case] = ms
                        key = (name, case)
                        if "wait_for_response" in signature:
                            waits.setdefault(name, []).append(case)
                        assert signatures.setdefault(key, signature) == signature
                        total += 1
                        failed += int(name == "fault")
                    assert set(cases) == set(lab.CASES)
                    times.append(cases)
                if name == "trace":
                    print(
                        "trace", i, round(median(times[1][k] - times[0][k] for k in lab.CASES), 2)
                    )
    for group, variants in waits.items():
        print(group, len(variants), sorted(set(variants)))
    print("summaries", total, "negative", failed, "damaged", len(IDENTITY) + 5)
    assert total == 176 and failed == 16


if __name__ == "__main__":
    assert __debug__
    main(Path(sys.argv[1]))
