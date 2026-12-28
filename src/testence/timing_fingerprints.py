"""Bounded offline accounting for fresh post-step engine reads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Only these labels can leave the ledger. Do not copy arbitrary operation
# metadata, selector strings or any part of a fingerprint into the report.
_METHODS = frozenset(
    {
        "click",
        "fill",
        "select",
        "expect_text",
        "expect_visible",
        "expect_hidden",
        "expect_value",
        "expect_disabled",
        "expect_enabled",
        "expect_checked",
        "expect_unchecked",
        "expect_attribute",
        "check",
        "uncheck",
        "press",
        "hover",
    }
)


@dataclass
class _Group:
    n: int = 0
    us: int = 0
    empty: int = 0
    empty_us: int = 0
    errors: int = 0
    error_us: int = 0

    def add(self, us: int, status: str | None) -> None:
        self.n += 1
        self.us += us
        if status == "empty":
            self.empty += 1
            self.empty_us += us
        elif status in ("invalid", "error"):
            self.errors += 1
            self.error_us += us

    def result(self) -> dict[str, int | float | None]:
        return {
            "n": self.n,
            "ms": self.us / 1000 if self.n else None,
            "empty": self.empty,
            "empty_ms": self.empty_us / 1000 if self.n else None,
            "errors": self.errors,
            "error_ms": self.error_us / 1000 if self.n else None,
        }


class FingerprintReads:
    """Consume matched steps before the profiler applies its slow-step cutoff."""

    def __init__(self) -> None:
        self.total = _Group()
        self.groups: dict[str, _Group] = {}
        self.stored = self.inline = self.unmeasured = self.invalid = 0
        self.fields = self.field_empty = self.field_errors = 0

    def add(
        self, start: dict[str, Any], end: dict[str, Any], self_ms: float, children: int
    ) -> None:
        timed = "fingerprint_read_us" in end
        target = start.get("target")
        fp = end.get("fingerprint")
        status = end.get("fingerprint_status")
        if "fingerprint_source" in start:
            self.invalid += 1
            return
        if end.get("status") != "ok" or target is None:
            self.invalid += (
                timed
                or fp is not None
                or status is not None
                or "fingerprint_kept" in end
                or "fingerprint_source" in end
            )
            return
        before, after = start.get("operation"), end.get("operation")
        method = None
        if before is not None or after is not None:
            if (
                not isinstance(before, dict)
                or not isinstance(after, dict)
                or not isinstance(method := after.get("method"), str)
                or before.get("method") != method
                or before.get("dispatch") != "not_called"
                or after.get("dispatch") != "returned"
            ):
                self.invalid += 1
                return
        if (
            not isinstance(target, str)
            or not target
            or start.get("step") != end.get("step")
            or start.get("proof_id") != end.get("proof_id")
            or start.get("variant_id") != end.get("variant_id")
            or start.get("case_id") != end.get("case_id")
            or type(end.get("depth", 0)) is not int
            or type(end.get("children", children)) is not int
        ):
            self.invalid += 1
            return
        present = isinstance(fp, dict) and bool(fp)
        if "fingerprint_source" in end:
            from .assurance import _scope_error, attempt_scope
            from .engine._fingerprint import valid_field_fingerprint

            if (
                end["fingerprint_source"] != "visible_value"
                or method != "expect_value"
                or not isinstance(after, dict)
                or after.get("producer") != "testence.dsl.steps.Actions.expect_value"
                or not isinstance(after.get("engine_type"), str)
                or not after["engine_type"]
                or before != {**after, "dispatch": "not_called"}
                or _scope_error(start) is not None
                or attempt_scope(start) != attempt_scope(end)
                or timed
                or "fingerprint_kept" in end
                or children != 0
                or end.get("children", 0) != 0
                or not (
                    (valid_field_fingerprint(fp) and status is None)
                    or (fp is None and status in ("empty", "error", "invalid"))
                )
            ):
                self.invalid += 1
                return
            self.inline += 1
            self.fields += 1
            self.field_empty += status == "empty"
            self.field_errors += status in ("invalid", "error")
            return
        if "fingerprint_kept" in end:
            if end["fingerprint_kept"] == "stored" and not timed and fp is None and status is None:
                self.stored += 1
            else:
                self.invalid += 1
            return
        if method == "expect_table":
            if not timed and isinstance(fp, dict) and fp.get("tag") == "table" and status is None:
                self.inline += 1
            else:
                self.invalid += 1
            return
        # Older ledgers can omit both the reason and the timer for an
        # absent fingerprint. Never infer a successful read or an error.
        if not (
            (present and status is None)
            or (fp is None and status in ("empty", "error", "invalid"))
            or (not timed and fp is None and status is None)
        ):
            self.invalid += 1
            return
        if not timed:
            self.unmeasured += 1
            return
        us = end["fingerprint_read_us"]
        # The step and each child duration were independently rounded to 0.1 ms.
        if (
            type(us) is not int
            or not 0 <= us < 10**18
            or us > round(self_ms * 1000) + 50 * (1 + children)
            or us > round(end["duration_ms"] * 1000) + 50
        ):
            self.invalid += 1
            return
        label = method if method is not None and method in _METHODS else "other"
        if label not in self.groups:
            self.groups[label] = _Group()
        self.groups[label].add(us, status)
        self.total.add(us, status)

    def result(self, *, complete: bool) -> dict[str, Any] | None:
        if not (self.total.n or self.stored or self.inline or self.invalid or self.unmeasured):
            return None
        return {
            "complete": complete and not (self.invalid or self.unmeasured),
            "stored": self.stored,
            "inline": self.inline,
            **(
                {
                    "inline_fields": {
                        "n": self.fields,
                        "empty": self.field_empty,
                        "errors": self.field_errors,
                    }
                }
                if self.fields
                else {}
            ),
            "unmeasured": self.unmeasured,
            "invalid": self.invalid,
            **self.total.result(),
            "by_method": {
                key: row.result()
                for key, row in sorted(self.groups.items(), key=lambda item: (-item[1].us, item[0]))
            },
        }


def render_fingerprints(row: dict[str, Any] | None, top: int, label: str = "") -> list[str]:
    if not row:
        return []
    prefix = f"{label} " if label else ""
    cost = f"{row['ms']:.3f} ms" if row["n"] else "no measured reads"
    lines = [
        f"  {prefix}fingerprint reads x{row['n']}  {cost} inside steps  "
        f"empty {row['empty']}, errors {row['errors']}, stored {row['stored']}, inline {row['inline']}"
    ]
    if fields := row.get("inline_fields"):
        lines.append(
            f"    inline field diagnostics x{fields['n']}  empty {fields['empty']}, errors {fields['errors']}"
        )
    if not row["complete"]:
        lines.append(
            f"  Partial fingerprint timing. Unmeasured {row['unmeasured']}, invalid {row['invalid']}"
        )
    for method, group in list(row["by_method"].items())[:top]:
        details = ""
        if group["empty"]:
            details += f"  empty {group['empty']} ({group['empty_ms']:.3f} ms)"
        if group["errors"]:
            details += f"  errors {group['errors']} ({group['error_ms']:.3f} ms)"
        lines.append(f"    {method} x{group['n']}  {group['ms']:.3f} ms{details}")
    return lines
