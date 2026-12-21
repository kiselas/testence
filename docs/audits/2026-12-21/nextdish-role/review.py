"""Join the local ND-058 probe to complete ledgers. Emit aggregates, never page data."""

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from testence.assurance import ui_steps
from testence.comparison import compare_runs
from testence.metrics import load_run

KEY = ("case_id", "variant_id", "attempt_id", "proof_id")
FAILURES = {"menu-admin.ru.core-041.tag": "ui", "menu-admin.ru.core-041.published": "api"}


def identity(row):
    return tuple(row[k] for k in KEY)


def snapshot(path):
    events = load_run(path)
    assert events[-1]["run_status"] == "failed" and not events[-1].get("integrity_errors")
    costs = Counter()
    calls = Counter()
    for event in events:
        if event["kind"] == "test.waits":
            for operation, record in event["by_op"].items():
                if operation in ("expect_visible", "expect_hidden", "expect_text", "click"):
                    for outcome, data in record["outcomes"].items():
                        costs[operation, outcome] += data["ms"]
                        calls[operation, outcome] += data["n"]
    print(path.name, "engine ms", [(k, calls[k], round(ms, 1)) for k, ms in sorted(costs.items())])
    groups = defaultdict(list)
    for event in events:
        if event.get("test"):
            groups[identity(event)].append(event)
    assert len(groups) == 23
    proofs = Counter()
    violations = {}
    clicks = {}
    steps = {}
    for key, group in groups.items():
        obs = [e for e in group if e["kind"] == "assertion"]
        ui = {e["assertion_id"] for e in obs if e["oracle_kind"] == "ui"}
        assert set(ui_steps(group)) == ui
        for e in obs:
            proofs[e["oracle_kind"]] += 1
            if e["outcome"] == "failed":
                violations[e["assertion_id"]] = e["oracle_kind"]
        starts = {e["step"]: e for e in group if e["kind"] == "step.start"}
        ends = {e["step"]: e for e in group if e["kind"] == "step.end"}
        assert starts.keys() == ends.keys()
        tab = opened = 0
        for step, start in starts.items():
            end = ends[step]
            # Independent of the probe, the reviewed storefront helper marks
            # the entry and exit of each secondary tab in the ledger.
            if start["intent"] == "Открыть витрину во второй вкладке":
                assert tab == 0 and end["status"] == "ok"
                opened += 1
                tab = opened
            elif start["intent"] == "Вернуться к владельцу для очистки":
                assert tab > 0 and end["status"] == "ok"
                tab = 0
            assert start["seq"] < end["seq"] and not start.get("weakenings")
            op = start.get("operation", {}).get("method")
            short = (*key[:2], step)
            assert short not in steps
            steps[short] = (op, start.get("target"), end["status"], end.get("operation"))
            if op == "click":
                assert (
                    end["status"] == "ok"
                    and not end["children"]
                    and end["operation"]["dispatch"] == "returned"
                )
                clicks[(*key, step)] = (
                    start["target"].partition("=")[0],
                    end.get("fingerprint"),
                    end["duration_ms"],
                    tab,
                )
        assert tab == 0
    assert proofs == {"ui": 67, "api": 19, "custom": 11} and violations == FAILURES
    assert len(steps) == 660 and len(clicks) == 139
    print(
        path.name,
        "run ms",
        events[-1]["duration_ms"],
        "click ms",
        round(sum(v[2] for v in clicks.values()), 1),
    )
    return steps, clicks


def join(clicks, rows):
    joined = {}
    for row in rows:
        key = (*identity(row), row["step"])
        assert key in clicks and key not in joined, "unknown or duplicate observation"
        kind, fp, _, tab = clicks[key]
        assert row["tab"] == tab, "click attributed to the wrong tab"
        assert row["kind"] == kind and row["present"] == bool(fp), (
            "wrong target or fingerprint presence"
        )
        assert 0 < row["ns"] <= row["total"] and row["document"] >= 1 and row["stable"]
        assert row["before"] <= row["document"] == row["after"]
        if kind == "role":
            assert row["evaluated"] and row["prior_evals"] >= row["prior_roles"]
        joined[key] = row
    assert joined.keys() == clicks.keys(), "incomplete timing"
    return list(joined.values())


def controls(clicks, rows):
    for bad in (
        rows[:-1],
        rows + [rows[0]],
        [{**rows[0], "proof_id": "wrong"}] + rows[1:],
        [{**rows[0], "present": not rows[0]["present"]}] + rows[1:],
        [{**r, "tab": 0} for r in rows],
        [{**rows[0], "stable": False}] + rows[1:],
    ):
        try:
            join(clicks, bad)
        except AssertionError:
            continue
        raise RuntimeError("missed invalid trace")
    print("rejected 6 corrupted traces")


def describe(rows):
    if not rows:
        return "-"
    values = sorted(r["ns"] / 1e6 for r in rows)
    return dict(
        n=len(rows),
        median=round(statistics.median(values), 3),
        p95=round(values[math.ceil(0.95 * len(values)) - 1], 3),
        sum_ms=round(sum(values), 2),
        click_ms=round(sum(r["total"] for r in rows) / 1e6, 2),
        present=sum(r["present"] for r in rows),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    report = compare_runs(args.baseline, args.profile)
    print("differences", report["counts"])
    for side in ("baseline", "current"):
        assert report[side]["observed"] == report[side]["required"] == 97
    # Keep the exact comparison as the final gate. Describe a trace even
    # when the pair is not equivalent, never erase dynamic expectations.
    for row in report["changes"]:
        for item in row.get("assertions", []):
            print(item["assertion_id"], item["reasons"])
    before, old = snapshot(args.baseline)
    after, new = snapshot(args.profile)
    diff = [k for k in before if before[k] != after.get(k)]
    print("changed steps", len(diff))
    assert before == after

    def fingerprints(clicks):
        return {(*k[:2], k[-1]): v[1] for k, v in clicks.items()}

    a, b = fingerprints(old), fingerprints(new)
    changed = [key for key in a if a[key] != b[key]]
    print("changed click fingerprints", len(changed))
    with args.trace.open(encoding="utf-8") as stream:
        samples = [json.loads(line) for line in stream]
    rows = join(new, samples)
    controls(new, rows)
    roles = [r for r in rows if r["kind"] == "role"]
    print("all", describe(rows))
    print("role", describe(roles))
    print("secondary tab", describe([r for r in rows if r["tab"]]))
    print("role absent", describe([r for r in roles if not r["present"]]))
    print("role present", describe([r for r in roles if r["present"]]))
    print("role first eval", describe([r for r in roles if not r["prior_evals"]]))
    print(
        "role first after other eval",
        describe([r for r in roles if r["prior_evals"] and not r["prior_roles"]]),
    )
    print("role repeated", describe([r for r in roles if r["prior_roles"]]))
    print("css", describe([r for r in rows if r["kind"] == "css"]))
    print("new document during click", sum(r["before"] != r["after"] for r in rows))
    assert not changed, "post-click diagnostics changed"
    assert not report["changes"], "changed assertions or variants"


if __name__ == "__main__":
    main()
