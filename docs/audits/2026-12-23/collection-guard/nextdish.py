"""Local collection only. Pin the suite before injecting faults in disposable copies."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from time import perf_counter

from testence.contracts import load_plan
from testence.evidence import RUN_ID_ENV
from tests.owned_pytest import run_pytest

REVISION = "135437be8b459b826ef19cc776fbc177b5686580"
# Fixed input fingerprints transcribed from the revision's five parameter tables.
# No inventory entry comes from a pytest collection or any event log.
PARAMETERS = {
    "edge-cases.ru.core-230": "variant-038b0fed44e0c98cc744",
    "edge-cases.ru.core-231": "variant-42052c5ce3a51ea950f8",
    "edge-cases.ru.core-232": "variant-f537cbd7337b811c6f03",
    "menu-admin.ru.core-049": "variant-f82f3511dc26798f73c5",
    "menu-admin.ru.core-050": "variant-a845d415995805788fdd",
    "menu-admin.ru.core-053": "variant-e185a10498bbad93dcc2",
    "menu-admin.ru.core-054": "variant-1164a741e90c6500b68c",
    "menu-admin.ru.core-055": "variant-9c31d572c019370b28d0",
    "menu-admin.ru.core-060": "variant-fddd2a2a06c33e526e46",
    "menu-admin.ru.core-061": "variant-419ed7c82a8a044d60d3",
    "menu-admin.ru.core-062": "variant-5547c440e8fef7da0275",
    "public-menu.ru.core-139": "variant-d8111a54f0ee2a053071",
    "public-menu.ru.core-140": "variant-588d0858393526d8e84f",
    "public-menu.ru.core-141": "variant-5a557cb6c2db0afd2f01",
}
TABLET = "public-menu.ru.core-140"


def prepare(repo, root):
    root.mkdir()
    archive = root / "suite.zip"
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "archive",
            "--format=zip",
            f"--output={archive}",
            REVISION,
            "tests_e2e/testence",
            "data/russian.json",
        ],
        check=True,
    )
    source = root / "source"
    with zipfile.ZipFile(archive) as snapshot:
        snapshot.extractall(source)
    source = source / "tests_e2e" / "testence"
    plans = [load_plan(p) for p in sorted((source / "specs").glob("*.md"))]
    assert len(plans) == 97
    assert sum(a.required for p in plans for a in p.assertions) == 3238
    bindings = []
    for plan in plans:
        assert plan.project_id == "nextdish"
        for scenario in plan.scenarios:
            (claim,) = scenario.claims
            assert any(a.required and a.claim_id == claim for a in plan.assertions)
            bindings.append(
                dict(
                    plan_id=plan.id,
                    case_id=scenario.id,
                    claim_id=claim,
                    variant_id=PARAMETERS.get(scenario.id, "default"),
                )
            )
    cases = {b["case_id"] for b in bindings}
    assert len(cases) == len(bindings) == 166 and cases >= PARAMETERS.keys()
    inventory = dict(
        schema="testence/variant-inventory/1", project_id="nextdish", bindings=bindings
    )
    path = root / "expected.json"
    path.write_text(json.dumps(inventory, sort_keys=True), encoding="utf-8")
    print("inventory", len(bindings), hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)
    return source, path


def sample(source, inventory, label, guarded=True, changed=False, dropped=False, early=False):
    path = source.parent / label
    shutil.copytree(
        source, path, ignore=shutil.ignore_patterns("test_layout.py") if dropped else None
    )
    if changed:
        script = path / "test_layout.py"
        text = script.read_text(encoding="utf-8")
        before = "pytest.param(key, (width, height),"
        assert text.count(before) == 1
        # The display ID is still 768x1024. The value given to pytest differs.
        script.write_text(
            text.replace(before, "pytest.param(key, (769 if n == 140 else width, height),"),
            encoding="utf-8",
        )
    # A standalone path outside the suite can change pytest's root discovery.
    flags = [f"--testence-variant-inventory={inventory}"] if guarded else []
    if early:
        flags.append("--nd058-early-logins")
    env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""}
    env["ND058_APP_ROOT"] = str(source.parents[1])
    for key in (RUN_ID_ENV, "PYTEST_XDIST_WORKER", "TESTENCE_RUNS_ROOT"):
        env.pop(key, None)
    start = perf_counter()
    result = run_pytest(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "testence.pytest_plugin",
            "-p",
            "no:cacheprovider",
            "-q",
            "--collect-only",
            "--testence-headless",
            "--testence-runs-root",
            str(path / "runs"),
            *flags,
            ".",
        ],
        cwd=path,
        env=env,
        timeout=90,
    )
    elapsed = perf_counter() - start
    (path / "pytest.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == (4 if guarded and (changed or dropped) else 0), (
        label,
        result.returncode,
    )
    (log,) = (path / "runs").glob("*/run.jsonl")
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert events[-1]["kind"] == "run.end" and events[-1]["exit_code"] == result.returncode
    assert not any(
        e["kind"] in {"test.start", "test.end", "api.request", "native.used"} for e in events
    )
    print(label, log.parent.name, result.returncode, round(elapsed, 3), flush=True)
    if result.returncode:
        (error,) = [e["error"] for e in events if e["kind"] == "collection.error"]
        assert events[-1]["collection_errors"] == 1
        if changed:
            assert "missing (1)" in error and "unexpected (1)" in error
            assert TABLET in error and PARAMETERS[TABLET] in error
        else:
            assert "missing (3)" in error and "unexpected" not in error
            assert all(PARAMETERS[f"public-menu.ru.core-{n}"] in error for n in (139, 140, 141))
        return
    (collection,) = [e for e in events if e["kind"] == "collection.end"]
    assert collection["selected"] == len(collection["cases"]) == 166 and not collection["errors"]
    assert collection["nodeids"] == [c["nodeid"] for c in collection["cases"]]
    return collection["cases"]


def trial(repo, root):
    source, inventory = prepare(repo, root)
    original = sample(source, inventory, "original", guarded=False)
    assert original == sample(source, inventory, "checked")
    reordered = sample(source, inventory, "login", early=True)
    assert original != reordered
    assert {c["nodeid"]: c for c in original} == {c["nodeid"]: c for c in reordered}
    fault = sample(source, inventory, "undetected", guarded=False, changed=True)
    assert [c["nodeid"] for c in original] == [c["nodeid"] for c in fault]
    assert [
        a["case_id"]
        for a, b in zip(original, fault, strict=True)
        if a["variant_id"] != b["variant_id"]
    ] == [TABLET]
    sample(source, inventory, "tablet", changed=True)
    sample(source, inventory, "absent", dropped=True)
    print("verified", len(original), "cases", len(PARAMETERS), "parameters, two faults")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    trial(args.repo.resolve(), args.out.resolve())
