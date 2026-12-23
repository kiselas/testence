"""Run independent, synthetic UI populations. No saved ledger is edited."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from testence.ci import evaluate_ci
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.identity import variant_id
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors
from tests.test_negative_proof import _pytest

SEEDS = ("standard", "compact")
POPULATIONS = {"pair": SEEDS, "single": ("standard",), "swap": ("standard", "wide")}
PLAN = {
    "schema": "testence/planspec/2",
    "id": "shop.save",
    "project_id": "shop",
    "title": "Confirmation after Save",
    "claims": [
        {"id": "visible", "statement": "Save replaces Waiting with Saved", "oracles": ["ui"]}
    ],
    "assertions": [{"id": "a.visible", "claim_id": "visible", "oracle": "ui", "expected": "Saved"}],
    "scenarios": [{"id": "save", "title": "Save", "claims": ["visible"]}],
    "x-testence-ui": {
        "a.visible": {
            "check": "expect_text",
            "target": "testid='message'",
            "actions": [{"method": "click", "target": "role='button' name='Save'"}],
        }
    },
}
SETTINGS = {
    "project_id": "shop",
    "base_url": "http://127.0.0.1:1",
    "timeout_ms": 1500,
    "controls": {"drop-save": {"description": "Save handler omitted", "claims": ["visible"]}},
}
TEST = '''
import json
from pathlib import Path
from urllib.parse import quote

import pytest

from testence.engine import Target


def page(layout, broken):
    widths = {"standard": 480, "compact": 280, "wide": 720}
    handler = "" if broken else """onclick="document.querySelector('output').textContent='Saved'" """
    html = (
        f'<main style="width:{widths[layout]}px"><button {handler}>Save</button>'
        '<output data-testid="message">Waiting</output></main>'
    )
    return "data:text/html," + quote(html)


@pytest.mark.parametrize("layout", json.loads(Path(__file__).with_name("layouts.json").read_text()))
@pytest.mark.testence(plan="plan.json", case_id="save", claims=["visible"])
def test_save(ex, layout, testence_control):
    ex.goto(page(layout, testence_control is not None and testence_control.name == "drop-save"))
    message = Target("testid", "message")
    ex.expect_text(message, "Waiting")
    ex.click(Target("role","button",name="Save"))
    ex.expect_text(message, "Saved", claim_id="visible", assertion_id="a.visible")
'''


def write(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def pin(root):
    path = root / "expected.json"
    write(
        path,
        {
            "schema": "testence/variant-inventory/1",
            "project_id": "shop",
            "bindings": [
                dict(
                    plan_id="shop.save",
                    case_id="save",
                    variant_id=variant_id({"layout": seed})[0],
                    claim_id="visible",
                    controls=["drop-save"],
                )
                for seed in SEEDS
            ],
        },
    )
    write(root / "plan.json", PLAN)
    return path


def populate(root, name, layouts, broken):
    directory = root / (name + ("-negative" if broken else "-positive"))
    directory.mkdir()
    write(directory / "testence.json", SETTINGS)
    write(directory / "plan.json", PLAN)
    write(directory / "layouts.json", layouts)
    (directory / "test_save.py").write_text(TEST, encoding="utf-8")
    args = ["--testence-control", "drop-save"] if broken else []
    result, run = _pytest(directory, directory / "runs", "--testence-headless", *args)
    (directory / "pytest.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == int(broken), directory.name
    loaded = LoadedRun.from_events(load_run(run), run)
    assert not loaded.integrity_errors
    assert len(loaded.tests) == len(layouts)
    expected = ("failed", "violated") if broken else ("passed", "verified")
    assert all((t.status, t.assurance) == expected for t in loaded.tests), directory.name
    assert {t.variant_id for t in loaded.tests} == {variant_id({"layout": x})[0] for x in layouts}
    if not broken:
        assert not ui_plan_errors(loaded, load_plan(root / "plan.json"))
    print(directory.name, loaded.run_id, len(layouts), *expected, flush=True)
    return run


def main(root):
    start = perf_counter()
    root.mkdir()
    inventory = pin(root)
    runs = {
        (name, broken): populate(root, name, layouts, broken)
        for name, layouts in POPULATIONS.items()
        for broken in (False, True)
    }
    for baseline, control, expected, pinned in (
        ("pair", "pair", (0, 0, 0), {"standard": "proven", "compact": "proven"}),
        ("single", "single", (0, 0, 10), {"standard": "proven", "compact": "missing"}),
        (
            "swap",
            "swap",
            (0, 0, 10),
            {"standard": "proven", "compact": "missing", "wide": "unexpected"},
        ),
        ("pair", "single", (0, 10, 10), {"standard": "proven", "compact": "inconclusive"}),
    ):
        green = runs[baseline, False]
        negative = runs[control, True]
        exits = []
        for mode, options in (
            ("claims", {}),
            ("observed", dict(require_variant_proof=True)),
            ("pinned", dict(variant_inventory=inventory)),
        ):
            receipt = evaluate_ci(
                run_dir=green,
                run_id=green.name,
                test_exit=0,
                quality_mode="proven",
                ui_plan=root / "plan.json",
                negative_runs=[negative],
                **options,
            )
            write(root / f"{baseline}-{control}-{mode}.json", receipt)
            if mode == "pinned":
                bindings = receipt["quality"]["negative_proof"]["variants"]["bindings"]
                assert len(bindings) == len(pinned)
                assert {r["variant_id"]: r["outcome"] for r in bindings} == {
                    variant_id({"layout": layout})[0]: outcome for layout, outcome in pinned.items()
                }
            exits.append(receipt["final_exit"])
            print(
                baseline,
                control,
                mode,
                exits[-1],
                receipt["quality"]["negative_proof"]["variants"]["counts"],
                flush=True,
            )
        assert tuple(exits) == expected
    print("seconds", round(perf_counter() - start, 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
