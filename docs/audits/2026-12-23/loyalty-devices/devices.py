"""Compare old and new NextDish action rules on unmodified and perturbed local evidence."""

import argparse
import json
from itertools import combinations
from pathlib import Path
from time import perf_counter

from matrix import ensure, matrix, partition, violations
from stand import loyalty_devices

from testence.assurance import ui_steps
from testence.ui_policy import _action_index

# Coordinates from S8-256, before any new form anchors.
GAPS = {
    301: {
        24540,
        24542,
        24544,
        24562,
        24564,
        24602,
        24668,
        24676,
        24680,
        24780,
        24784,
        24803,
        24807,
    },
    322: {24338, 24340, 24346, 24360},
    340: {22888},
}
NEW = {
    301: {"first.menu", "second.menu", "first.operator", "second.operator"},
    322: {"cash.menu", "visit.menu", "cash.operator", "visit.operator", "visit.selected"},
    340: {"first.menu", "repeat.menu", "owner.entry"},
}
TABLE = 340


def results(group):
    start, events, *_ = group
    declared = {a["id"]: a for a in start["assertions"]}
    actual = [e for e in events if e["kind"] == "assertion"]
    outcomes = {e["assertion_id"]: e["outcome"] for e in actual}
    ensure(
        len(actual) == len(declared) == len(start["assertions"])
        and declared.keys() == outcomes.keys()
        and all(a["required"] for a in declared.values()),
        "missing, weak or duplicate assertion",
    )
    return {k: (a, outcomes[k]) for k, a in declared.items()}


def signature(events, i):
    return events[i]["operation"]["method"], events[i]["target"]


def relocate(events, edits):
    changed = events.copy()
    for (start, end), context in edits:
        for i in (start, end):
            row = events[i]
            changed[i] = {**row, "operation": {**row["operation"], "browser_context": context}}
    return changed


def result_moves(group, live, devices):
    """Reassign one visible result at a time, keeping simultaneous checks together."""
    _, events, _, steps, seen = group
    spans = _action_index(events)[0]
    bound = {}
    for key in live:
        if live[key].get("context_from"):
            bound.setdefault(spans[id(steps[key])], set()).add(key)
    count = 0
    for span, affected in bound.items():
        source = events[span[0]]["operation"]["browser_context"]
        ensure(source in devices, "result from undeclared browser")
        for context in devices - {source}:
            changed = relocate(events, [(span, context)])
            updated = ui_steps(changed)
            ensure(updated.keys() == steps.keys(), "result lost its binding")
            lost = violations(live, updated, seen, changed, *_action_index(changed))
            ensure(affected <= lost, "misattributed result accepted")
            count += 1
    return count


def compare_mutations(group, live, edits, samples):
    """Keep the original span map only for edits to context on paired click/fill edges."""
    _, events, _, steps, seen = group

    def evaluate(*, fast):
        begin = perf_counter()
        if fast:
            spans, index = _action_index(events)
            affected = {}
            for key, rule in live.items():
                for op in rule["actions"]:
                    affected.setdefault((op["method"], op["target"]), {})[key] = rule
        failures = []
        for edit in edits:
            changed = relocate(events, edit)
            if fast:
                # The two actions in a swap always have the same signature.
                (start, _), _context = edit[0]
                relevant = affected.get(signature(events, start), {})
                lost = violations(relevant, steps, seen, changed, spans, index)
            else:
                lost = violations(live, ui_steps(changed), seen, changed, *_action_index(changed))
            failures.append(sorted(lost))
        return failures, round((perf_counter() - begin) * 1000, 3)

    times = []
    for i in range(samples):
        order = (True, False) if i % 2 else (False, True)
        pair = {fast: evaluate(fast=fast) for fast in order}
        ensure(pair[False][0] == pair[True][0], "context sensitivity differs")
        times.append([pair[fast][1] for fast in (False, True)])
    return iter(pair[False][0]), times


def audit(number, old, new, samples):
    first, original, *_ = old
    start, events, rules, steps, seen = new
    case = first["case_id"]
    ensure(start["case_id"] == case and start["variant_id"] == first["variant_id"], "wrong case")
    before, after = results(old), results(new)
    added = after.keys() - before.keys()
    ensure(added == {case + "." + k for k in NEW[number]}, "unexpected new checks")
    ensure(all(after[k] == v for k, v in before.items()), "old assertion or outcome changed")
    ensure(all(k in seen and after[k][1] == "passed" for k in added), "new checks not proven")
    base, initial, _ = matrix(old, fast=False)
    current, errors, _ = matrix(new, fast=False)
    ensure(not initial and not errors, "original order rejected")
    ensure(base == matrix(old, fast=True)[0], "baseline index differs")
    ensure(current == matrix(new, fast=True)[0], "new index differs")
    pairs = dict(zip(sorted(current), sorted(base), strict=True))
    ensure(
        all(signature(events, i) == signature(original, j) for i, j in pairs.items()),
        "different dispatch sequence",
    )
    focus = {i for i, j in pairs.items() if original[j]["seq"] in GAPS[number]}
    ensure(len(focus) == len(GAPS[number]), "missing control")
    ensure(all(not base[pairs[i]] and current[i] for i in focus), "unprotected omission")
    ensure(all(current[i] or not base[j] for i, j in pairs.items()), "lost detection")
    anchors = (
        {"first.trigger", "repeat.trigger", "owner.count"}
        if number == TABLE
        else {k for k in NEW[number] if k.endswith((".menu", ".operator"))}
    )
    devices = {steps[case + "." + k]["operation"]["browser_context"] for k in anchors}
    ensure(len(devices) == len(anchors), "missing independent browser")
    live = {k: r for k, r in rules.items() if seen[k]["outcome"] == "passed"}
    spans = {i: (i, j) for entries in _action_index(events)[1].values() for i, j in entries}
    contexts = {i: events[i]["operation"]["browser_context"] for i in spans}
    ensure(set(contexts.values()) == devices, "unknown device")

    transfers = [
        [(spans[i], device)] for i in sorted(spans) for device in sorted(devices - {contexts[i]})
    ]
    exchanges = [
        [(spans[i], contexts[j]), (spans[j], contexts[i])]
        for i, j in combinations(sorted(spans), 2)
        if contexts[i] != contexts[j] and signature(events, i) == signature(events, j)
    ]
    results_iter, times = compare_mutations(new, live, transfers + exchanges, samples)

    def local_gap(changed):
        if number == TABLE:
            return False
        return bool(loyalty_devices.report(changed, {start["proof_id"]: case})["unproven"])

    ensure(not local_gap(events), "form audit rejected original")
    missed = []
    moved = []
    swapped = []
    focused = 0
    policy_moves = 0
    policy_swaps = 0
    for i, span in sorted(spans.items()):
        changed = events.copy()
        row = events[span[1]]
        changed[span[1]] = {**row, "operation": {**row["operation"], "dispatch": "not_called"}}
        if not current[i] and not local_gap(changed):
            missed.append(events[i]["seq"])
    for edit in transfers:
        (((i, _), _context),) = edit
        lost = next(results_iter)
        if i in focus:
            ensure(lost, "action moved to another device was accepted")
            focused += 1
        if lost:
            policy_moves += 1
        elif not local_gap(relocate(events, edit)):
            moved.append(events[i]["seq"])
    for edit in exchanges:
        if next(results_iter):
            policy_swaps += 1
        elif not local_gap(relocate(events, edit)):
            swapped.append([events[i]["seq"] for (i, _), _context in edit])
    ensure(next(results_iter, None) is None, "unexpected trailing result")
    return dict(
        case=case,
        run=start["run_id"],
        retained=len(before),
        added=len(added),
        failed=sorted(k for k, (_, outcome) in after.items() if outcome != "passed"),
        ui=len(steps),
        actions=len(spans),
        policy_before=sum(map(bool, base.values())),
        policy_now=sum(map(bool, current.values())),
        focus=len(focus),
        focus_moves=focused,
        moves=len(spans) * (len(devices) - 1),
        policy_moves=policy_moves,
        swaps=len(exchanges),
        pairs_ms=times,
        policy_swaps=policy_swaps,
        wrong_results=result_moves(new, live, devices),
        missed=missed,
        moved=moved,
        swapped=swapped,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_specs", type=Path)
    parser.add_argument("privacy", type=Path)
    parser.add_argument("limits", type=Path)
    parser.add_argument("--table", type=Path)
    parser.add_argument("--pairs", type=int, default=1)
    args = parser.parse_args()
    ensure(args.pairs > 0, "missing reference comparison")
    clock = perf_counter()
    groups = partition(Path("runs/nd058-476"), args.baseline_specs)
    reports = []
    for case, path in ((301, args.privacy), (322, args.limits), (TABLE, args.table)):
        if path is None:
            continue
        suite = "table-service" if case == TABLE else "loyalty"
        (old,) = (g for g in groups if g[0]["case_id"] == f"{suite}.ru.core-{case}")
        (new,) = partition(path, Path("specs"))
        reports.append(audit(case, old, new, args.pairs))
    print(json.dumps({"reports": reports, "elapsed_ms": round((perf_counter() - clock) * 1000, 2)}))


if __name__ == "__main__":
    main()
