"""Angular Material select using its combobox and controlled listbox semantics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from testence.engine import Target
from testence.kits import _support


@dataclass(frozen=True)
class Select:
    ex: Any = field(repr=False, compare=False)
    label: str
    target: Target

    def choose(self, label: str) -> None:
        _support.choose_controlled_option(self.ex, self.target, self.label, label)


def select(ex: Any, label: str, *, within: Target | None = None) -> Select:
    """Find the combobox by its exact accessible name, optionally within a scope."""
    return Select(ex, label, Target("role", "combobox", name=label, exact=True, within=within))


__all__ = ["Select", "select"]
