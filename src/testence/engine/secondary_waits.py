"""Forward timings from the current secondary Actions engine, without its raw details."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

# A test may enter the same sibling repeatedly or switch to another inside a
# composite step. A token restores the enclosing step even after a failure.
active: ContextVar[tuple[object, list[dict[str, Any]]] | None] = ContextVar(
    "testence_secondary_waits", default=None
)


def summary(entry: dict[str, Any]) -> dict[str, Any]:
    from testence import timing_rows, timing_state, timing_visibility
    from testence.timing_deadlines import confirmation
    from testence.timing_waits import OPERATIONS

    op = entry["op"]
    row = {
        "op": op if op in OPERATIONS else "other",
        "detail": "secondary browser",
        "ms": entry["ms"],
        "ok": entry["ok"],
    }
    if op in ("observe_together", "expect_table") and entry.get("condition") in (
        "matched",
        "mismatch",
        "ambiguous",
    ):
        row["condition"] = entry["condition"]
    if op == "open(navigate)" and entry.get("router_probe") in ("fallback", "mutation"):
        row["router_probe"] = entry["router_probe"]
    if "confirmation" in entry and (sample := confirmation(entry)):
        row["confirmation"] = sample
    if "visibility_probes" in entry and (probes := timing_visibility.sample(entry)):
        row["visibility_probes"] = probes
    if "text_probes" in entry and (probes := timing_visibility.sample(entry, text=True)):
        row["text_probes"] = probes
    if ("state_probes" in entry or "field_probes" in entry) and (
        state := timing_state.sample(entry)
    ):
        row["field_probes" if "field_probes" in entry else "state_probes"] = state
    if "row_samples" in entry and (readings := timing_rows.sample(entry)):
        row["row_samples"] = readings
        if "row_cost" in entry and (cost := timing_rows.cost(entry, readings)):
            row["row_cost"] = cost
    return row
