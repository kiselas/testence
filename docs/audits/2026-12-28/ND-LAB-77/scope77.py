"""An explicit second UI contract. Neither test retries or revises a locator."""

import os
import sys
from pathlib import Path

import orders77

SUFFIX = " within=(css='#checkout')"
ACTION = "role='button' name='Save'"
ARMS = ("page", "panel")


def prepare(bench, mode):
    orders77.prepare(bench, "stock" if mode == "duplicate" else mode)
    button = "<button>Save</button>"
    bench.FORM = bench.FORM.replace("<label>", '<section id="checkout"><label>').replace(
        button, '<button id="submit">Save</button></section>'
    )
    assert bench.FORM.count('id="checkout"') == bench.FORM.count('id="submit"') == 1
    assert "if(!event.isTrusted) return;" in bench.FORM
    if mode == "duplicate":
        bench.FORM = bench.FORM.replace(
            "</button></section>", "</button><button>Save</button></section>"
        )
    if arm == "panel":
        shared = bench.PLAN["x-testence-ui"]["a.visible"]["actions"]
        assert shared[1] == dict(method="click", target=ACTION)
        shared[1]["target"] += SUFFIX
        assert all(rule["actions"] == shared for rule in bench.PLAN["x-testence-ui"].values())
        target = 'Target("role","button",name="Save")'
        assert bench.TEST.count(target) == 1
        bench.TEST = bench.TEST.replace(
            target, 'Target("role","button",name="Save",within=Target("css","#checkout"))'
        )
        if mode == "probe":
            expected = 'internal:role=button[name="Save"s]'
            assert bench.START_PROBE.count(expected) == 1
            bench.START_PROBE = bench.START_PROBE.replace(expected, "#checkout >> " + expected)
    bench.write(folder / f"{name}.form.json", bench.FORM)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    name, arm, mode, size = sys.argv[2:6]
    revision = sys.argv[6] if len(sys.argv) > 6 else orders77.REV
    assert revision in (orders77.REV, "candidate")
    assert arm in ARMS and mode in ("stock", "probe", "duplicate") and size in ("small", "large")
    orders77.folder = folder
    orders77.name = name
    orders77.arm = size
    orders77.run.cycle.trial.prepare = prepare
    orders77.run.cycle.trial.cell(
        folder, folder.parent / revision, name, 4 if mode == "duplicate" else 32, mode
    )
