"""Ant Design Table addressed by accessible name and stable row key."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from testence.engine import Target
from testence.kits import _support


@dataclass(frozen=True)
class Table:
    ex: Any = field(repr=False, compare=False)
    target: Target
    title: str

    def row(self, key: str) -> Target:
        """Return the row with the exact Ant Design ``data-row-key``."""
        return Target("css", f"tr[data-row-key={_support.css_string(key)}]", within=self.target)

    def click(self, key: str, button: str) -> None:
        """Click the exactly named button in the uniquely matched row."""
        row = self.row(key)
        self.ex.expect_count(row, 1, intent=f"one row {key!r} in {self.title!r}")
        self.ex.click(
            Target("role", "button", name=button, exact=True, within=row),
            intent=f"click {button!r} in row {key!r} of {self.title!r}",
        )


def table(ex: Any, name: str, *, within: Target | None = None) -> Table:
    """Find a named table, or an unnamed table in an exactly named region.

    Selection is resolved when this function is called. Ambiguous names fail rather
    than silently choosing a table; call it after the table has rendered.
    """
    named = Target("role", "table", name=name, exact=True, within=within)
    region = Target("role", "region", name=name, exact=True, within=within)
    named_count = ex.count(named)
    region_count = ex.count(region)
    if named_count:
        if named_count != 1 or region_count > 1:
            raise AssertionError(f"table {name!r}: ambiguous named table or region")
        if (
            region_count
            and ex.count(Target("role", "table", name=name, exact=True, within=region)) != 1
        ):
            raise AssertionError(f"table {name!r}: named table and region are different")
        return Table(ex, named, name)
    if region_count != 1:
        raise AssertionError(f"table {name!r}: expected one named table or region")
    nested = Target("role", "table", within=region)
    if ex.count(nested) != 1:
        raise AssertionError(f"table {name!r}: region must contain exactly one table")
    return Table(ex, nested, name)


__all__ = ["Table", "table"]
