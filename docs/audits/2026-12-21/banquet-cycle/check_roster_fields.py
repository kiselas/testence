"""Compare S8-176 with the full checked-in PlanSpec. Never update that plan."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import roster_fields as source

from testence.contracts import load_plan
from testence.ui_policy import ui_rules

PLAN = Path("specs/banquet-roster.md")
DIGEST = "sha256:fd8d6272a20cca71842d6b468a87b54667c451b1b4712493552ebba6aa23782d"
SLOTS = ("t1", "t2", "t3", "t4", "t5", "t6", "edit", "prior")
REPEATS = 500


def belongs(key: str) -> bool:
    return key.removeprefix(source.CLAIM + ".").split(".")[0] in SLOTS


def baseline() -> dict:
    plan = load_plan(PLAN)
    ui_rules(plan)
    if plan.digest != DIGEST:
        raise ValueError("Review the changed PlanSpec before comparing fragments")
    body = json.loads(
        PLAN.read_text(encoding="utf-8").split("```testence-planspec")[1].split("```")[0]
    )
    return {
        "assertions": [a for a in body["assertions"] if belongs(a["id"])],
        "x-testence-ui": {k: r for k, r in body["x-testence-ui"].items() if belongs(k)},
    }


def render(fragment: dict) -> str:
    return json.dumps(fragment, ensure_ascii=False, indent=2, allow_nan=False)


def controls(wanted: str) -> int:
    visits = source.VISITS
    variants = (
        visits[:-1],
        visits[:5] + visits[6:],
        visits + (visits[0],),
        (visits[0], replace(visits[1], names=("Вера ND2",)), *visits[2:]),
        (*visits[:-1], replace(visits[-1], after="t1.saved")),
        (*visits[:-1], replace(visits[-1], after="retained")),
        (*visits[:-1], replace(visits[-1], number=2)),
        (*visits[:-1], replace(visits[-1], prior=None)),
        (*visits[:-1], replace(visits[-1], names=("Анна ND1", "Иван ND1"))),
    )
    for variant in variants:
        try:
            output = source.expand(variant)
        except ValueError:
            continue
        if render(output) == wanted:
            raise ValueError("Missed altered visit matrix")
    aid = source.CLAIM + ".t6.name2"
    for fault in ("api", "optional", "action", "id", "target"):
        candidate = deepcopy(source.expand())
        assertion = next(a for a in candidate["assertions"] if a["id"] == aid)
        rule = candidate["x-testence-ui"][aid]
        if fault == "api":
            assertion["oracle"] = "api"
        elif fault == "optional":
            assertion["required"] = False
        elif fault == "action":
            rule["actions"].clear()
        elif fault == "target":
            rule["target"] = rule["target"].replace("child(2)", "child(1)")
        else:
            del assertion["id"]
        if render(candidate) == wanted:
            raise ValueError(f"Missed altered {fault}")
    return len(variants) + 5


if __name__ == "__main__":
    fragment = baseline()
    expected = render(fragment)
    if render(source.expand()) != expected:
        raise ValueError("Expanded assertions or action bindings differ from the checked-in plan")
    caught = controls(expected)
    start = perf_counter()
    for _ in range(REPEATS):
        source.expand()
    ms = 1000 * (perf_counter() - start) / REPEATS
    lines = Path(source.__file__).read_text(encoding="utf-8").splitlines()
    print(
        "sample fields",
        len(fragment["assertions"]),
        len(fragment["x-testence-ui"]),  # noqa: T201
        "source",
        len(lines),
        "expanded",
        len(expected.splitlines()),
        "controls",
        caught,
        "ms",
        round(ms, 4),
    )
