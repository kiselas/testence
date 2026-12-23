"""Exact, order-independent HTML table checks. Cell values stay in the reviewed plan."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .contracts.plan import PlanSpec
    from .engine import Target


_SIMPLE = r"[.#]?[A-Za-z_][\w-]*(?:[.#][A-Za-z_][\w-]*)*"
_PATH = re.compile(rf"css='({_SIMPLE}(?: {_SIMPLE})*)'")


def validate(aid: str, rule: Mapping[str, Any]) -> None:
    if not _PATH.fullmatch(rule["target"]):
        raise ValueError(f"{aid}: use a simple unfiltered CSS path to the table")
    columns = rule.get("columns")
    if (
        not isinstance(columns, list)
        or not columns
        or any(type(c) is not int or c < 1 for c in columns)
        or len(set(columns)) != len(columns)
    ):
        raise ValueError(f"{aid}: table columns must be distinct positive integers")
    rows = rule.get("rows")
    if (
        not isinstance(rows, list)
        or not rows
        or any(
            not isinstance(row, list)
            or len(row) != len(columns)
            or any(not isinstance(s, str) or not s or s.strip() != s for s in row)
            for row in rows
        )
    ):
        raise ValueError(f"{aid}: provide nonempty exact text for every selected cell")


def declaration(rule: dict[str, Any]) -> dict[str, Any]:
    """Bind the exact reviewed projection without copying its values to assertion events."""
    data = json.dumps([rule["columns"], rule["rows"]], separators=(",", ":")).encode()
    return {
        "target": rule["target"],
        "table_digest": "sha256:" + hashlib.sha256(data).hexdigest(),
        "row_count": len(rule["rows"]),
    }


def declarations(plan: PlanSpec) -> dict[str, dict[str, Any]]:
    rules = (plan.extensions or {}).get("x-testence-ui")
    if not isinstance(rules, dict):
        return {}
    return {
        aid: declaration(rule)
        for aid, rule in rules.items()
        if isinstance(rule, dict) and rule.get("check") == "expect_table"
    }


def bind(plan: PlanSpec | None, target: Target, aid: str, claim: str) -> dict[str, Any]:
    if plan is None or not any(
        s.id == aid and s.claim_id == claim and s.oracle == "ui" and s.required
        for s in plan.assertions
    ):
        raise ValueError("expect_table requires a required UI assertion in a bound plan")
    rule = (plan.extensions or {}).get("x-testence-ui", {}).get(aid)
    if not isinstance(rule, dict) or rule.get("check") != "expect_table":
        raise ValueError(f"{aid}: missing reviewed table")
    if target.describe() != rule["target"]:
        raise ValueError(f"{aid}: table target differs from the plan")
    validate(aid, rule)
    return rule
