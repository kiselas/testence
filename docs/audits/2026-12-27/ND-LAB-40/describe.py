"""Measure description formatting independently from live browser resolution."""

from itertools import product
from statistics import median
from timeit import Timer
from unittest.mock import patch

from testence.engine import Target
from testence.engine.protocol import TARGET_KINDS


def before(self):
    parts = [f"{self.kind}={self.value!r}"]
    if self.name:
        parts.append(f"name={self.name!r}")
    if self.nth is not None:
        parts.append(f"nth={self.nth}")
    if not self.matches_exactly():
        parts.append("substring")
    if self.within is not None:
        parts.append(f"within=({self.within.describe()})")
    return " ".join(parts)


direct = Target.describe


def short(self):
    first = f"{self.kind}={self.value!r}"
    if self.name is None and self.nth is None and self.matches_exactly():
        if self.within is None:
            return first
        return f"{first} within=({self.within.describe()})"
    parts = [first]
    if self.name is not None:
        parts.append(f"name={self.name!r}")
    if self.nth is not None:
        parts.append(f"nth={self.nth}")
    if not self.matches_exactly():
        parts.append("substring")
    if self.within is not None:
        parts.append(f"within=({self.within.describe()})")
    return " ".join(parts)


def run(fn, target):
    with patch.object(Target, "describe", fn):
        return Timer(target.describe).timeit(number=30000) * 1e9 / 30000


def profile():
    parent = Target("css", 'fieldset[data-line="50"]')
    table = Target("role", "table", name="Позиции")
    cases = {
        "simple": Target("css", "#preview12"),
        "named": Target("role", "button", name="Сохранить"),
        "text": Target("text", "Строка"),
        "field": Target("label", "Единица продажи", within=parent),
        "nested": Target(
            "role",
            "button",
            name="Выбрать",
            nth=1,
            exact=False,
            within=Target("role", "row", nth=3, within=table),
        ),
    }
    options = (before, direct, short)
    for name, target in cases.items():
        data = {fn: [] for fn in options}
        for i in range(12):
            order = options[i % 3 :] + options[: i % 3]
            for fn in order if i % 2 else reversed(order):
                data[fn].append(run(fn, target))
        print(
            "ns",
            name,
            [
                (
                    fn.__name__,
                    round(median(v), 1),
                    sum(x < y for x, y in zip(v, data[before], strict=True)),
                )
                for fn, v in data.items()
            ],
        )
    count = 0
    for kind, value, name, nth, exact, within in product(
        TARGET_KINDS,
        ("", "a'b", "Лист\n"),
        (None, "", 'X"Y'),
        (None, 0, -1),
        (None, False, True),
        (None, parent, table),
    ):
        target = Target(kind, value, name, nth, exact, within)
        reference = before(target)
        if name == "":
            prefix = f"{kind}={value!r}"
            reference = prefix + " name=''" + reference[len(prefix) :]
        assert direct(target) == short(target) == reference
        count += 1
    print(count, "equivalent with explicit empty names")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    profile()
