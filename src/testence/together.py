"""Plan and observation contract for several properties of one UI row."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .contracts import PlanSpec
    from .engine import Target
    from .engine.protocol import RowCheck


def declarations(plan: PlanSpec) -> dict[str, dict[str, str]]:
    rules = (plan.extensions or {}).get("x-testence-ui")
    if not isinstance(rules, dict):
        return {}
    return {
        aid: {key: rule[key] for key in ("check", "target", "together")}
        for aid, rule in rules.items()
        if isinstance(rule, dict) and "together" in rule
    }


def validate_groups(
    rules: Mapping[str, Any], claims: dict[str, str], expected: dict[str, str | None]
) -> None:
    from .contracts._validation import identifier

    groups: dict[str, list[str]] = defaultdict(list)
    for aid, rule in rules.items():
        if "together" not in rule:
            continue
        name = identifier(rule, "together", aid)
        groups[name].append(aid)
        method = rule["check"]
        if method == "expect_text":
            if not (expected[aid] or "").strip():
                raise ValueError(f"{aid}: grouped text needs exact plan text")
        elif method in ("expect_enabled", "expect_disabled"):
            if expected[aid] not in (None, method.removeprefix("expect_")):
                raise ValueError(f"{aid}: conflicting button state")
        else:
            raise ValueError(f"{aid}: together requires exact text or a button state")
    for name, ids in groups.items():
        if not 2 <= len(ids) <= 8 or len({claims[i] for i in ids}) != 1:
            raise ValueError(f"{name}: together needs 2 to 8 assertions in one claim")
        keys = set()
        for aid in ids:
            rule = rules[aid]
            _validate_css_description(aid, rule["target"])
            if rule.get("transition_from", rule.get("actions_after")) in ids:
                raise ValueError(f"{name}: simultaneous checks cannot depend on each other")
            key = (rule["target"], rule["check"] == "expect_text")
            if key in keys:
                raise ValueError(f"{name}: duplicate property of one target")
            keys.add(key)


_SIMPLE = r"[.#]?[A-Za-z_][\w-]*(?:[.#][A-Za-z_][\w-]*)*"
_ROW = _SIMPLE + r"(?::has\(svg\.[A-Za-z_][\w-]*\))?"


def _validate_css_description(aid: str, description: str) -> None:
    """Reject unsupported CSS in canonical Target descriptions during preparation."""
    child, _, parent = description.rpartition(" within=(")
    if not child:
        child, parent = description, ""
    if child.startswith("css=") and not re.fullmatch(rf"css='{_SIMPLE}'", child):
        raise ValueError(f"{aid}: together requires a simple CSS property selector")
    if parent.startswith("css=") and not re.fullmatch(rf"css='{_ROW}'\)", parent):
        raise ValueError(f"{aid}: together requires a non-positional CSS row")


def _address(target: Target, *, row: bool = False) -> None:
    if target.nth is not None or not target.matches_exactly() or not target.value.strip():
        raise ValueError("together requires exact, non-positional targets")
    if target.kind == "css" and not re.fullmatch(_ROW if row else _SIMPLE, target.value):
        raise ValueError("unsupported CSS selector for together")


def bind(
    plan: PlanSpec | None, group: str, targets: Mapping[str, Target]
) -> tuple[Target, list[RowCheck]]:
    from .engine.protocol import RowCheck

    if not plan:
        raise ValueError("expect_together requires a bound plan")
    if not isinstance(group, str) or not group:
        raise ValueError("expect_together requires a group ID")
    members = {aid: r for aid, r in declarations(plan).items() if r["together"] == group}
    if not members or members.keys() != targets.keys():
        raise ValueError(f"{group}: supply exactly the planned assertion IDs")
    checks = []
    row = None
    for spec in plan.assertions:
        if spec.id not in members:
            continue
        rule = members[spec.id]
        target = targets[spec.id]
        parent = target.within
        if not parent or parent.within or (row is not None and row != parent):
            raise ValueError("together needs the same single enclosing row for every target")
        row = parent
        _address(row, row=True)
        _address(target)
        if target.describe() != rule["target"]:
            raise ValueError(f"{spec.id}: target differs from the plan")
        checks.append(RowCheck(spec.id, spec.claim_id, rule["check"], target, spec.expected))
    if row is None or len(checks) != len(members) or not 2 <= len(checks) <= 8:
        raise ValueError(f"{group}: incomplete assertion group")
    return row, checks


def expected_ui(group: str, method: str, target: str, value: str | None) -> dict[str, Any]:
    data: dict[str, Any] = {"together": group, "check": method, "target": target}
    if method == "expect_text":
        data.update(text=value, exact=True, unique=True)
    else:
        data.update(enabled=method == "expect_enabled")
    return data


def observed_ui(expected: dict[str, Any], reason: str | None) -> dict[str, Any]:
    if reason:
        return {"error": reason}
    if expected["check"] == "expect_text":
        return {"target": expected["target"], "matched": True, "unique": True}
    return expected.copy()
