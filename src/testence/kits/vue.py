"""Named dialogs rendered outside the application's ``#app`` root.

This describes the rendered portal location; it does not detect Vue's mechanism.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from testence.engine import Target


@dataclass(frozen=True)
class Teleport:
    ex: Any = field(repr=False, compare=False)
    name: str
    target: Target

    def button(self, name: str) -> Target:
        return Target("role", "button", name=name, exact=True, within=self.target)

    def click(self, name: str) -> None:
        self.ex.expect_visible(self.target, intent=f"the portal dialog {self.name!r} is visible")
        outside = self.ex.read_js(
            f"check {self.name!r} is outside #app",
            "element => !!document.getElementById('app') && !element.closest('#app')",
            target=self.target,
        )
        if not outside:
            raise AssertionError(
                f"portal dialog {self.name!r} is inside #app or the root is absent"
            )
        self.ex.click(self.button(name), intent=f"press {name!r} in {self.name!r}")


def teleport(ex: Any, name: str) -> Teleport:
    """A visible named dialog outside ``#app``; no framework detection is implied."""
    return Teleport(ex, name, Target("role", "dialog", name=name, exact=True))


__all__ = ["Teleport", "teleport"]
