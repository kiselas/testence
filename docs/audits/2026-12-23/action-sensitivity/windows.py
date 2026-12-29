"""What can an earlier submission stand in for? Replay action policy only, on synthetic events."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from matrix import ensure, matrix, partition, violations

from testence.assurance import ui_steps
from testence.contracts import load_plan
from testence.ui_policy import _action_index, ui_rules


def refuse(group, positions):
    _, events, rules, _, seen = group
    changed = events.copy()
    touched = set()
    for spans in _action_index(events)[1].values():
        for start, end in spans:
            seq = events[start]["seq"]
            if seq not in positions:
                continue
            row = events[end]
            changed[end] = {**row, "operation": {**row["operation"], "dispatch": "not_called"}}
            touched.add(seq)
    ensure(touched == positions, "incomplete control")
    return violations(rules, ui_steps(changed), seen, changed, *_action_index(changed))


def trial(group, plan, positions):
    start, events, original, steps, seen = group
    prefix = start["case_id"] + "."
    rules = deepcopy(ui_rules(plan))
    if prefix == "loyalty.ru.core-301.":
        boundaries = {
            "second.card": "first.card",
            "second.marketing": "first.card",
            "second.qr": "first.card",
            "second.before.ui": "first.before.ui",
            "first.after.ui": "second.login",
            "second.after.ui": "first.after.ui",
        }
        # The first QR is opened after both cards exist. Require both clicks in order.
        qr = rules[prefix + "second.qr"]["actions"]
        qr.append(dict(qr[-1]))
    else:
        ensure(prefix == "loyalty.ru.core-322.", "unknown plan")
        boundaries = {"visit.card": "after"}
    for key, prior in boundaries.items():
        rule = rules[prefix + key]
        ensure("actions_after" not in rule and "transition_from" not in rule, "existing boundary")
        rule["actions_after"] = prefix + prior
    proposed = replace(plan, extensions={**plan.extensions, "x-testence-ui": rules})
    candidate = ui_rules(proposed)
    ensure(candidate.keys() == original.keys(), "unexpected UI checks")
    reviewed = start, events, candidate, steps, seen
    ensure(not refuse(group, set()) and not refuse(reviewed, set()), "initial action mismatch")
    ensure(not refuse(group, positions), "baseline already rejects missing group")
    ensure(
        refuse(reviewed, positions) == {prefix + k for k in boundaries}, "wrong affected assertions"
    )
    offsets = {i for i, row in enumerate(events) if row["seq"] in positions}
    before = matrix(group, fast=False)[0]
    after = matrix(reviewed, fast=False)[0]
    ensure(after == matrix(reviewed, fast=True)[0], "joint audit differs")
    ensure(
        {i for i, v in before.items() if v} <= {i for i, v in after.items() if v}, "lost detection"
    )
    ensure({i for i in after if after[i] and not before[i]} == offsets, "wrong isolated refusals")
    print(
        start["case_id"],
        "eligible",
        len(before),
        "before",
        sum(map(bool, before.values())),
        "candidate",
        sum(map(bool, after.values())),
        "joint violations",
        len(boundaries),
    )


def main():
    specs = Path("specs")
    plans = {p.digest: p for f in specs.glob("*.md") for p in (load_plan(f),)}
    groups = partition(Path("runs/nd058-476"), specs)
    for case, positions in {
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
    }.items():
        (group,) = (g for g in groups if g[0]["case_id"] == f"loyalty.ru.core-{case}")
        trial(group, plans[group[0]["plan_digest"]], positions)


if __name__ == "__main__":
    main()
