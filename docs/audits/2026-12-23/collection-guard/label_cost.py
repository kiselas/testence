"""Evaluate report diagnostics in isolation and within the unmodified assurance gate."""

import argparse
import gc
import json
import tracemalloc
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from quality_cost import REF, module, replicated

from testence import ci, ui_policy
from testence.export import LoadedRun


def baseline(directory):
    gate = module(directory / "ci.py")
    policy = module(directory / "ui_policy.py")
    gate.OutcomeLabels = policy.OutcomeLabels = module(
        directory / "_outcome_labels.py"
    ).OutcomeLabels
    return gate, policy.review_ui_plans


def sample(clean, count):
    affected = {t.proof_id for t in (clean.tests[::999] if count == 2 else clean.tests[:count])}
    assert len(affected) == count
    events = [e for e in clean.events if e["kind"] != "assertion" or e["proof_id"] not in affected]
    view = LoadedRun.from_events(events, clean.run_dir)
    assert view.run_status == "passed" and not view.integrity_errors
    assert len(view.tests) == 1000 and all(t.status == "passed" for t in view.tests)
    assert {t.proof_id for t in view.tests if t.assurance != "verified"} == affected
    refs = [e["event_id"] for e in events if e["kind"] == "test.end" and e["proof_id"] in affected]
    assert len(set(refs)) == len(refs) == count
    return view, refs


def call(version, run, plan):
    gate, review = version
    with (
        patch.object(ui_policy, "review_ui_plans", review),
        patch.object(gate, "_load_run", lambda *a, **kw: run),
    ):
        return gate.evaluate_ci(
            run_dir=run.run_dir,
            run_id=run.run_id,
            test_exit=0,
            quality_mode="assurance",
            ui_plan=plan,
        )


def measure(functions, pairs):
    times = [[], []]
    peaks = [[], []]
    reference = functions[0]()
    assert functions[1]() == reference
    for i in range(pairs):
        for slot in (i % 2, 1 - i % 2):
            gc.collect()
            start = perf_counter_ns()
            result = functions[slot]()
            times[slot].append((perf_counter_ns() - start) / 1e6)
            assert result == reference
            del result
    for i in range(2):
        for slot in (i, 1 - i):
            gc.collect()
            tracemalloc.start()
            try:
                result = functions[slot]()
                peaks[slot].append(tracemalloc.get_traced_memory()[1])
            finally:
                tracemalloc.stop()
            assert result == reference
            del result
    a, b = map(median, times)
    diffs = [y - x for x, y in zip(*times, strict=True)]
    print(
        "ms",
        round(a, 3),
        round(b, 3),
        "delta",
        round(median(diffs), 3),
        "wins",
        sum(d < 0 for d in diffs),
        "/",
        pairs,
        "peak bytes",
        *map(max, peaks),
        flush=True,
    )


def locate(version, view):
    index = version[0].OutcomeLabels(view)
    return [index(t) for t in view.tests if t.assurance != "verified"]


def mixed(root, versions, pairs):
    # Two local failures, then a different review plan rejects all attempts.
    view, affected = sample(replicated(root), 2)
    expected = [e["event_id"] for e in view.events if e["kind"] == "test.end"]
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["title"] += " (different synthetic review)"
    with TemporaryDirectory() as work:
        path = Path(work) / "changed.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        functions = [lambda impl=impl: call(impl, view, path) for impl in versions]
        old = functions[0]()
        assert old == functions[1]() and old["final_exit"] == ci.QUALITY_FAILURE_EXIT
        errors = old["quality"]["errors"]
        assert REF.findall(errors[0]) == affected
        mismatches = [e for e in errors if e.endswith("missing or changed approved UI plan")]
        assert len(mismatches) == 1000 and REF.findall(" ".join(mismatches)) == expected
        print("mixed", len(mismatches), end=" ", flush=True)
        measure(functions, pairs)


def run_trial(root, versions, pairs, counts):
    clean = replicated(root)
    for count in counts:
        view, expected = sample(clean, count)
        if count:
            for labels in versions:
                assert REF.findall(" ".join(locate(labels, view))) == expected
            print("labels", count, end=" ", flush=True)
            measure([lambda impl=impl: locate(impl, view) for impl in versions], pairs)
        for plan in (None, root / "plan.json"):
            functions = [lambda impl=impl: call(impl, view, plan) for impl in versions]
            old = functions[0]()
            assert old == functions[1]()
            assert old["final_exit"] == (ci.QUALITY_FAILURE_EXIT if count else 0)
            if count:
                assert REF.findall(old["quality"]["errors"][0]) == expected
                assert set(REF.findall(" ".join(old["quality"]["errors"]))) == set(expected)
            print("approved" if plan else "assurance", count, end=" ", flush=True)
            measure(functions, pairs)


def check_live(roots, versions):
    for root in roots:
        (path,) = (root / "runs").iterdir()
        receipts = []
        for gate, review in versions:
            with patch.object(ui_policy, "review_ui_plans", review):
                receipts.append(
                    gate.evaluate_ci(
                        run_dir=path,
                        run_id=path.name,
                        test_exit=0,
                        quality_mode="assurance",
                        ui_plan=root / "plan.json",
                    )
                )
        assert receipts[0] == receipts[1]
        errors = receipts[0]["quality"]["errors"]
        assert receipts[0]["final_exit"] == 10 and len(errors) == 5
        raw = LoadedRun.from_directory(path)
        assert len(raw.tests) == 48 and not raw.integrity_errors
        ids = [
            e["event_id"]
            for e in raw.events
            if e["kind"] == "test.end" and e["assurance"] != "verified"
        ]
        assert len(ids) == 2
        assert sorted(REF.findall(" ".join(errors))) == sorted(ids * 3)
        print("verified", path.name, *ids, "exact receipt", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("green", type=Path)
    parser.add_argument("negative", type=Path, nargs="+")
    parser.add_argument("--pairs", type=int, default=16)
    parser.add_argument("--mixed", action="store_true")
    parser.add_argument("--counts", nargs="+", type=int, choices=(0, 2, 1000), default=[0, 2, 1000])
    args = parser.parse_args()
    versions = [baseline(args.baseline), (ci, ui_policy.review_ui_plans)]
    check_live(args.negative, versions)
    if args.mixed:
        mixed(args.green, versions, args.pairs)
    else:
        run_trial(args.green, versions, args.pairs, args.counts)
