"""Audit only. Copy as conftest.py inside a synthetic serial collect-only project."""

import argparse
import json
import shutil
import statistics
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from testence.identity import variant_id
from testence.variant_proof import Binding, load_inventory

EXPECTED = tuple(range(300, 1300))
OUTSIDER = 1400


def compare(items, inventory):
    # Reuse the identities actually assigned by the plugin. These keys are private.
    from testence.pytest_plugin import _CONTRACT_KEY, _IDENTITY_KEY

    seen = Counter()
    for item in items:
        identity, contract = item.stash[_IDENTITY_KEY], item.stash[_CONTRACT_KEY]
        assert contract is not None
        for claim in {
            a.claim_id
            for a in contract.plan.assertions
            if a.required and a.claim_id in contract.claims
        }:
            seen[
                Binding(
                    identity["project_id"],
                    contract.plan.id,
                    identity["case_id"],
                    identity["variant_id"],
                    claim,
                )
            ] += 1
    # In this corpus one test is expected per binding. Multiple independent tests of
    # one claim may be valid elsewhere. Only a separate owner policy can decide that.
    return {
        "missing": sorted(inventory.bindings.keys() - seen.keys()),
        "unexpected": sorted(seen.keys() - inventory.bindings.keys()),
        "repeated": sorted(key for key, n in seen.items() if n > 1),
    }


def pytest_collection_finish(session):
    assert session.config.option.collectonly
    root = Path(__file__).parent
    t0 = perf_counter_ns()
    inv = load_inventory(root.parent / "expected.json", "shop")
    t1 = perf_counter_ns()
    diff = compare(session.items, inv)
    t2 = perf_counter_ns()
    result = dict(
        count=len(session.items), read_ms=(t1 - t0) / 1e6, compare_ms=(t2 - t1) / 1e6, diff=diff
    )
    (root / "result.json").write_text(json.dumps(result), encoding="utf-8")


def pytest_runtest_setup(item):
    raise AssertionError("This experiment is collection only")


def binding(width):
    return Binding("shop", "shop.save", "save", variant_id({"width": width})[0], "visible")


def main(root):
    from exercise import PLAN, SETTINGS, write

    from tests.test_negative_proof import _pytest

    root.mkdir()
    wanted = [binding(w)._asdict() for w in EXPECTED]
    for row in wanted:
        del row["project_id"]
    write(
        root / "expected.json",
        dict(schema="testence/variant-inventory/1", project_id="shop", bindings=wanted),
    )
    cases = {
        "all": (EXPECTED, None, None, None),
        "reordered": (EXPECTED[::-1], None, None, None),
        "absent": (EXPECTED[:-1], 1299, None, None),
        "replaced": ((OUTSIDER, *EXPECTED[1:]), 300, OUTSIDER, None),
        "duplicate": ((*EXPECTED[:500], 799, *EXPECTED[501:]), 800, None, 799),
        "extra": ((*EXPECTED, OUTSIDER), None, OUTSIDER, None),
    }
    source = '''
import json
from pathlib import Path
from urllib.parse import quote

import pytest
from testence.engine import Target


@pytest.mark.parametrize("width", json.loads(Path(__file__).with_name("widths.json").read_text()))
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["visible"])
def test_save(ex, width, testence_control):
    broken = testence_control is not None and testence_control.name == "drop-save"
    handler = "" if broken else """onclick="document.querySelector('output').textContent='Saved'" """
    html = (
        f'<main style="width:{width}px"><button {handler}>Save</button>'
        '<output data-testid="message">Waiting</output></main>'
    )
    ex.goto("data:text/html," + quote(html))
    message = Target("testid","message")
    ex.expect_text(message,"Waiting")
    ex.click(Target("role","button",name="Save"))
    ex.expect_text(message,"Saved",claim_id="visible",assertion_id="a.visible")
'''
    samples = []
    for i, sequence in enumerate((list(cases), list(reversed(cases)))):
        for name in sequence:
            widths, missing, unexpected, repeated = cases[name]
            path = root / f"{i}-{name}"
            path.mkdir()
            write(path / "widths.json", widths)
            write(path / "plan.json", PLAN)
            write(path / "testence.json", SETTINGS)
            (path / "test_save.py").write_text(source, encoding="utf-8")
            shutil.copyfile(__file__, path / "conftest.py")
            start = perf_counter_ns()
            result, _ = _pytest(path, path / "runs", "--collect-only", "--testence-headless")
            elapsed = (perf_counter_ns() - start) / 1e6
            if result.returncode:
                (path / "failure.log").write_text(result.stdout + result.stderr, encoding="utf-8")
                raise AssertionError(f"collection {path.name} exited {result.returncode}")
            row = json.loads((path / "result.json").read_text(encoding="utf-8"))
            assert row["count"] == len(widths)
            assert row["diff"] == {
                k: [] if w is None else [list(binding(w))]
                for k, w in (
                    ("missing", missing),
                    ("unexpected", unexpected),
                    ("repeated", repeated),
                )
            }, name
            samples.append(
                (elapsed, row["read_ms"], row["compare_ms"], row["read_ms"] + row["compare_ms"])
            )
            print(path.name, row["count"], *(round(x, 3) for x in samples[-1]), flush=True)
    print("median", *(round(statistics.median(values), 3) for values in zip(*samples, strict=True)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)
