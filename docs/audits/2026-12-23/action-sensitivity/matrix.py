"""Audit missing click/fill dispatches on complete synthetic NextDish traces, offline only."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.evidence import read_serial_ledger
from testence.ui_policy import _action_error, _action_index, ui_rules


def ensure(ok, reason):
    if not ok:
        raise ValueError(reason)


def partition(run, specs):
    plans = {p.digest: p for f in specs.glob("*.md") for p in (load_plan(f),)}
    events = read_serial_ledger(run)
    ensure(events and all(x["run_id"] == run.name for x in events), "mixed run")
    groups = defaultdict(list)
    for x in events:
        if x.get("proof_id"):
            groups[x["proof_id"]].append(x)
        else:
            ensure(
                x["kind"] in {"run.start", "run.end", "collection.start", "collection.end"}
                or (x["kind"] == "note" and not x.get("case_id")),
                "unowned event",
            )
    result = []
    for group in groups.values():
        if all(x["kind"] == "note" for x in group):
            continue
        (start,) = [x for x in group if x["kind"] == "test.start"]
        (stop,) = [x for x in group if x["kind"] == "test.end"]
        ensure(start["seq"] < stop["seq"], "incomplete attempt")
        for field in (
            "case_id",
            "variant_id",
            "attempt_id",
            "plan_digest",
            "test_digest",
            "test",
            "worker",
        ):
            ensure(
                all(x.get(field) == start.get(field) for x in group if x["kind"] != "note"),
                "mixed " + field,
            )
        plan = plans[start["plan_digest"]]
        required = {a["id"] for a in start["assertions"] if a["required"] and a["oracle"] == "ui"}
        planned = {
            a.id
            for a in plan.assertions
            if a.required and a.oracle == "ui" and a.claim_id in start["claims"]
        }
        ensure(required == planned and required, "missing plan UI")
        steps = ui_steps(group)
        seen = {
            x["assertion_id"]: x
            for x in group
            if x["kind"] == "assertion" and x["oracle_kind"] == "ui"
        }
        ensure(required == set(steps) == set(seen), "incomplete UI binding")
        ensure(
            len(seen) == sum(x["kind"] == "assertion" and x["oracle_kind"] == "ui" for x in group),
            "duplicate UI",
        )
        rules = {k: r for k, r in ui_rules(plan).items() if k in required and r.get("actions")}
        result.append((start, group, rules, steps, seen))
    ensure(result, "empty run")
    return result


def violations(rules, steps, seen, events, spans, index):
    return {
        aid
        for aid, rule in rules.items()
        if _action_error(rule, steps[aid], steps, seen, spans, index, events)
    }


def matrix(group, *, fast):
    _, events, rules, steps, seen = group
    spans, index = _action_index(events)
    initial = violations(rules, steps, seen, events, spans, index)
    live = {k: r for k, r in rules.items() if k not in initial and seen[k]["outcome"] == "passed"}
    result = {}
    for key, entries in index.items():
        applicable = {
            k: r
            for k, r in live.items()
            if any((op["method"], op["target"]) == key[-2:] for op in r["actions"])
        }
        for i, (start, end) in enumerate(entries):
            if fast:
                reduced = {**index, key: entries[:i] + entries[i + 1 :]}
                lost = violations(applicable, steps, seen, events, spans, reduced)
            else:
                changed = events.copy()
                event = events[end]
                changed[end] = {
                    **event,
                    "operation": {**event["operation"], "dispatch": "not_called"},
                }
                # Rebuild UI bindings too. The artificial refusal preserves step boundaries.
                lost = violations(live, ui_steps(changed), seen, changed, *_action_index(changed))
            result[start] = sorted(lost)
    return result, sorted(initial), len(live)


def categories(group, changes, initial):
    _, events, rules, _, seen = group
    usage = defaultdict(set)
    for aid, rule in rules.items():
        for action in rule["actions"]:
            usage[action["method"], action["target"]].add(aid)
    result = {}
    for p, hits in changes.items():
        row = events[p]
        matching = usage[row["operation"]["method"], row["target"]]
        if hits:
            label = "detected"
        elif not rules:
            label = "no_action_rules"
        elif not matching:
            label = "unlisted_action"
        elif not any(k not in initial and seen[k]["outcome"] == "passed" for k in matching):
            label = "no_passing_result"
        else:
            label = "matched_but_not_necessary"
        result[p] = label
    return result


def audit(groups, *, fast):
    start = perf_counter()
    totals = Counter()
    records = []
    for group in groups:
        test, events, rules, steps, _ = group
        changes, initial, live = matrix(group, fast=fast)
        labels = categories(group, changes, initial)
        totals.update(labels.values())
        touched = sum(bool(ids) for ids in changes.values())
        totals.update(
            attempts=1,
            ui=len(steps),
            rules=len(rules),
            broken=len(initial),
            live=live,
            actions=len(changes),
            unbound=len(changes) - touched,
            no_rules=int(not rules),
            no_detection=int(bool(changes) and not touched),
        )
        records.append(
            dict(
                case=test["case_id"],
                variant=test["variant_id"],
                attempt=test["attempt_id"],
                broken=initial,
                actions=[
                    [events[p]["seq"], events[p]["operation"]["method"], ids, labels[p]]
                    for p, ids in sorted(changes.items())
                ],
            )
        )
    return {"totals": dict(totals), "records": records}, round((perf_counter() - start) * 1000, 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--specs", type=Path, default=Path("specs"))
    parser.add_argument("--pairs", type=int, default=1)
    parser.add_argument(
        "--indexed-only", action="store_true", help="Skip timing and full reference comparison"
    )
    args = parser.parse_args()
    groups = partition(args.run, args.specs)
    if args.indexed_only:
        ensure(args.pairs == 1, "--pairs requires reference mode")
        report, ms = audit(groups, fast=True)
        print(json.dumps({"run": args.run.name, "indexed_ms": ms, **report}))
        return
    ensure(args.pairs > 0, "empty comparison")
    times = []
    for i in range(args.pairs):
        pair = {
            fast: audit(groups, fast=fast) for fast in ((True, False) if i % 2 else (False, True))
        }
        ensure(pair[False][0] == pair[True][0], "different dispatch sensitivity")
        times.append([pair[fast][1] for fast in (False, True)])
    print(json.dumps({"run": args.run.name, "pairs_ms": times, **pair[False][0]}))


if __name__ == "__main__":
    main()
