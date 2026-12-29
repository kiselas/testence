"""A lazy Playwright selector for one DSL step. Never retain a DOM reply."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .protocol import Target

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page


def reusable(target: Target) -> bool:
    """Only immutable built-in addresses independent of Playwright settings."""
    while True:
        # A configurable test-id attribute can change even inside a step.
        if (
            type(target) is not Target
            or type(target.kind) is not str
            or target.kind == "testid"
            or target.nth is not None
            or type(target.value) is not str
            or (target.name is not None and type(target.name) is not str)
            or (target.exact is not None and type(target.exact) is not bool)
        ):
            return False
        if target.within is None:
            return True
        target = target.within


@dataclass(slots=True, repr=False)
class StepLocator:
    engine: object
    target: Target | None
    page: Page | None = None
    locator: Locator | None = None

    def clear(self) -> None:
        # Driver callbacks can keep a copy of the current context.
        self.engine = self.target = self.page = self.locator = None


active: ContextVar[StepLocator | None] = ContextVar("step_locator", default=None)
