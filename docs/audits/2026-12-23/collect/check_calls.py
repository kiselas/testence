"""Synthetic checks of helper discovery. No application data or imports."""

from copy import deepcopy

from review_calls import review

FILES = [
    ("test_order.py", "with ex.soft('batch'):\n    helper(ex)\n    ex.verify(collect=True)\n"),
    ("helpers.py", "def helper(ex):\n    ex.verify()\n"),
]
NAMES = ["first", "second", "ui"]
BASE = [
    dict(
        kind="test.start",
        assertions=[dict(id=k, claim_id="row", oracle="api" if k != "ui" else "ui") for k in NAMES],
    ),
    dict(kind="step.start", step="s1", intent="batch"),
    dict(
        kind="assertion",
        claim_id="row",
        assertion_id="first",
        oracle_kind="api",
        source="helpers.py:2",
    ),
    dict(
        kind="assertion",
        claim_id="row",
        assertion_id="second",
        oracle_kind="api",
        source="test_order.py:3",
    ),
    dict(kind="step.start", step="s2", intent="nested"),
    dict(kind="assertion", claim_id="row", assertion_id="ui", oracle_kind="ui"),
    dict(kind="step.end", step="s2"),
    dict(kind="step.end", step="s1"),
    dict(kind="test.end"),
]
BASE = [dict(e, proof_id="a") for e in BASE]


def require(ok):
    if not ok:
        raise ValueError("unexpected review")


def main():
    report = review(BASE, FILES)
    require(
        report["sites"]
        == {"helpers.py:2": {"calls": 1, "max_later_required": 2, "example_id": "first"}}
    )
    require(report["counts"] == dict(tests=1, groups=1, plain=1, collect=1))
    require(not review(BASE, FILES + [("alt.py", "with ex.step('batch'): pass")])["sites"])
    require(review(BASE, FILES[:1])["counts"]["unresolved"] == 1)
    dynamic = FILES[:1] + [("helpers.py", "def helper(ex):\n    ex.verify(collect=flag)")]
    require(review(BASE, dynamic)["counts"]["other"] == 1)
    nested = BASE[:2] + [BASE[4]] + BASE[2:4] + BASE[5:]
    require(not review(nested, FILES)["sites"])
    optional = deepcopy(BASE)
    optional[0]["assertions"][-1]["required"] = False
    require(review(optional, FILES)["sites"]["helpers.py:2"]["max_later_required"] == 1)
    forged = deepcopy(BASE)
    forged[0]["assertions"].append(forged[0]["assertions"][0])
    corruptions = [
        [],
        BASE[:-1],
        BASE[:7] + BASE[8:],
        BASE[:6] + BASE[7:],
        BASE + BASE,
        forged,
        BASE[:3] + BASE[2:],
        BASE[:2] + [dict(BASE[2], proof_id="b")] + BASE[3:],
        BASE[:2] + [dict(BASE[2], oracle_kind="ui")] + BASE[3:],
    ]
    for events in corruptions:
        try:
            review(events, FILES)
        except ValueError:
            continue
        raise ValueError("invalid input accepted")
    print("7 review controls passed,", len(corruptions), "invalid inputs rejected")


if __name__ == "__main__":
    main()
