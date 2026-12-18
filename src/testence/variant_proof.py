"""An optional owner-reviewed inventory for negative proof by variant."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from testence.contracts._validation import IDENTIFIER_RE


class Binding(NamedTuple):
    project_id: str
    plan_id: str
    case_id: str
    variant_id: str
    claim_id: str


@dataclass(frozen=True)
class VariantInventory:
    digest: str
    # None accepts any control targeting the claim. An allowlist only narrows it.
    bindings: dict[Binding, frozenset[str] | None]


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    document = dict(pairs)
    if len(document) != len(pairs):
        raise ValueError("duplicate key in variant inventory")
    return document


def load_inventory(path: Path | str, project_id: str) -> VariantInventory:
    raw = Path(path).read_bytes()
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    if (
        not isinstance(doc, dict)
        or set(doc) != {"schema", "project_id", "bindings"}
        or doc["schema"] != "testence/variant-inventory/1"
        or doc["project_id"] != project_id
        or not project_id
        or not isinstance(doc["bindings"], list)
        or not doc["bindings"]
    ):
        raise ValueError("expected testence/variant-inventory/1 for this project with bindings")
    fields = Binding._fields[1:]
    bindings: dict[Binding, frozenset[str] | None] = {}
    for i, row in enumerate(doc["bindings"]):
        if (
            not isinstance(row, dict)
            or set(row) - {"controls"} != set(fields)
            or any(
                not isinstance(row[k], str) or not IDENTIFIER_RE.fullmatch(row[k]) for k in fields
            )
        ):
            raise ValueError(f"invalid binding at index {i}")
        key = Binding(
            project_id, row["plan_id"], row["case_id"], row["variant_id"], row["claim_id"]
        )
        if key in bindings:
            raise ValueError(f"duplicate binding at index {i}")
        controls = row.get("controls")
        if "controls" in row and (
            not isinstance(controls, list)
            or not controls
            or any(not isinstance(c, str) or not IDENTIFIER_RE.fullmatch(c) for c in controls)
            or len(set(controls)) != len(controls)
        ):
            raise ValueError(f"expected a non-empty list of distinct controls at index {i}")
        bindings[key] = frozenset(controls) if controls else None
    return VariantInventory("sha256:" + hashlib.sha256(raw).hexdigest(), bindings)


def binding_label(row: dict[str, Any]) -> str:
    tests = ", ".join(row["tests"]) or "<absent>"
    identity = "/".join(row[k] or "?" for k in Binding._fields)
    return (
        f"{identity} {tests} ({row['outcome']})".replace("\n", " ")
        .replace("\r", " ")
        .replace("`", "'")
    )
