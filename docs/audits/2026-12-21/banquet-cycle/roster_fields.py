"""S8-176. Generate reviewable roster assertions from an independent, ordered table matrix."""

import json
from dataclasses import dataclass

CLAIM = "banquets.ru.core-465"
FIELD = "label='Гости за столом — по одному в строке'"
PANEL = ".serving-inspector .serving-guest-list"


@dataclass(frozen=True)
class Visit:
    key: str
    number: int
    seats: int
    names: tuple[str, ...]
    after: str
    prior: str | None = None


VISITS = (
    Visit("t1", 1, 2, ("Анна ND1", "Иван ND1"), "complete"),
    Visit("t2", 2, 8, ("Вера ND2", "Вера ND2"), "t1.saved"),
    Visit("t3", 3, 8, ("Лев ND3",), "t2.saved"),
    Visit("t4", 4, 8, ("Ева ND4", "Лия ND4"), "t3.saved"),
    Visit("t5", 5, 8, ("Алиса ND5",), "t4.saved"),
    Visit("t6", 6, 6, ("Олег ND6", "Ирина ND6"), "t5.saved"),
    Visit("edit", 1, 2, ("Анна ND1", "Марк ND1"), "editing", "Анна ND1\nИван ND1"),
)


def button(name: str) -> str:
    return f"role='button' name='{name}'"


def expand(visits: tuple[Visit, ...] = VISITS) -> dict:
    assertions = []
    rules = {}
    seen = {"complete", "editing"}

    def add(key: str, expected: str, selector: str, after: str, *targets: str) -> None:
        if key in seen or after not in seen or not expected.strip() or not targets:
            raise ValueError(f"Invalid ID, predecessor, expectation or action for {key}")
        seen.add(key)
        aid = f"{CLAIM}.{key}"
        assertions.append(
            {"id": aid, "claim_id": CLAIM, "oracle": "ui", "required": True, "expected": expected}
        )
        rules[aid] = {
            "check": "expect_value" if selector == FIELD else "expect_text",
            "target": FIELD if selector == FIELD else f"css='{selector}'",
            "actions": [
                {"method": "fill" if t == FIELD else "click", "target": t} for t in targets
            ],
            "actions_after": f"{CLAIM}.{after}",
        }

    for visit in visits:
        k = visit.key
        count = len(visit.names)
        if not 0 < count <= visit.seats:
            raise ValueError(f"Invalid guest list for {k}")
        title = "Стол молодожёнов" if visit.number == 1 else f"Гости · стол {visit.number}"
        actions = ["role='tab' name='План подачи'"] if visit.prior is not None else []
        actions.append(button(f"{title}, {visit.seats} гостей"))
        add(k + ".table", title, "aside.serving-inspector h3", visit.after, *actions)
        add(
            k + ".form",
            title,
            "dialog.serving-dialog[open] .serving-form-table",
            k + ".table",
            button("Список гостей"),
        )
        if visit.prior is not None:
            add("prior", visit.prior, FIELD, k + ".table", button("Список гостей"))
        amount = f"{count} из {visit.seats}"
        add(k + ".count", f"Указано {amount} гостей.", "#serving-roster-count", k + ".form", FIELD)
        add(k + ".saved", amount, PANEL + " h4 span", k + ".count", button("Сохранить"))
        for pos, name in enumerate(visit.names, 1):
            add(
                f"{k}.name{pos}",
                name,
                f"{PANEL} li:nth-child({pos})",
                k + ".count",
                button("Сохранить"),
            )
    return {"assertions": assertions, "x-testence-ui": rules}


if __name__ == "__main__":
    print(json.dumps(expand(), ensure_ascii=False, indent=2))  # noqa: T201
