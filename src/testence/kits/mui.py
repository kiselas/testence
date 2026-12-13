"""MUI Autocomplete addressed by its accessible name and controlled popup."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from testence.engine import Target
from testence.kits import _support


@dataclass(frozen=True)
class Autocomplete:
    ex: Any = field(repr=False, compare=False)
    target: Target
    label: str

    def choose(self, option: str) -> None:
        """Open the field and choose an exactly named option in its own popup."""
        _support.choose_controlled_option(self.ex, self.target, self.label, option)


def autocomplete(ex: Any, label: str, *, within: Target | None = None) -> Autocomplete:
    """Find the combobox by exact accessible name, optionally within a scope."""
    return Autocomplete(
        ex, Target("role", "combobox", name=label, exact=True, within=within), label
    )


__all__ = ["Autocomplete", "autocomplete"]
