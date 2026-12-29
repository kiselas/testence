"""Stable addresses link UI proofs, intent and green fingerprints."""

import pytest

from testence.engine import Target


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (Target("testid", "open"), "testid='open'"),
        (Target("css", "[data-id='x']"), "css=\"[data-id='x']\""),
        (Target("text", "План"), "text='План' substring"),
        (Target("text", "План", exact=True), "text='План'"),
        (Target("placeholder", "  Имя\t\n"), r"placeholder='  Имя\t\n'"),
        (Target("label", r"A\B", exact=False), r"label='A\\B' substring"),
        # Reviewed UI rules distinguish an unrestricted name from an empty
        # accessible name before applying nth (docs/en/ui-quality.md).
        (Target("role", "button"), "role='button'"),
        (Target("role", "button", name=""), "role='button' name=''"),
        (
            Target("role", "button", name="Открыть", nth=0, exact=False),
            "role='button' name='Открыть' nth=0 substring",
        ),
        (Target("role", "row", nth=-1), "role='row' nth=-1"),
        (
            Target(
                "text",
                "Да",
                nth=2,
                within=Target(
                    "role", "row", name="A", exact=False, within=Target("testid", "menu")
                ),
            ),
            "text='Да' nth=2 substring within=(role='row' name='A' substring within=(testid='menu'))",
        ),
    ],
)
def test_description_preserves_evidence_address(target: Target, expected: str) -> None:
    assert target.describe() == expected


def test_nested_description_respects_custom_target_methods() -> None:
    class Loose(Target):
        def matches_exactly(self) -> bool:
            return False

    class Scope(Target):
        def describe(self) -> str:
            return "custom area"

    target = Loose("label", "Item", within=Scope("css", ".panel"))
    assert target.describe() == "label='Item' substring within=(custom area)"
