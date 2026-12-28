"""Exercise partial collection and verify cold CLI deltas on saved synthetic evidence."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from testence.evidence.reader import read_pytest_shards
from testence.evidence.writer import EvidenceWriter
from testence.identity import proof_id
from testence.variant_comparison import ComparisonError, compare_variants
from tests.test_variant_collection import run


def receipt(root, name, extra):
    node = "test_ok.py::test_pass"
    case = dict(nodeid=node, project_id="shop", case_id="ok", variant_id="default")
    attempt = "attempt-controller-1"
    with EvidenceWriter(root, name, worker="", project_id="shop") as writer:
        writer.emit("run.start")
        if extra:
            writer.emit(extra)
        writer.emit(
            "collection.end", selected=1, errors=0, deselected=0, cases=[case], nodeids=[node]
        )
        writer.bind_test(
            node,
            identity=dict(
                **case, attempt_id=attempt, proof_id=proof_id(name, "ok", "default", attempt)
            ),
        )
        writer.emit("test.start", node)
        writer.emit("test.end", node, status="passed")
        writer.emit(
            "run.end", exit_code=0, run_status="passed", collection_errors=0, deselected=0, reruns=0
        )
    return writer.run_dir


def partial(root):
    root.mkdir()
    baseline = receipt(root, "baseline", "")
    assert compare_variants(baseline, baseline)["preserved"]
    for signal in (
        "collection.error",
        "collection.skip",
        "collection.deselected",
        "testplan.unresolved",
    ):
        path = receipt(root, signal.replace(".", "-"), signal)
        assert any(e["kind"] == signal for e in read_pytest_shards(path))
        try:
            compare_variants(baseline, path)
        except ComparisonError:
            print(signal, "refused")
        else:
            raise AssertionError(f"unhandled {signal}")


def module_skip(root):
    paths = []
    for name in ("complete", "partial"):
        target = root / name
        target.mkdir()
        (target / "testence.json").write_text('{"project_id":"shop"}')
        (target / "pytest.ini").write_text("[pytest]\n")
        (target / "test_ok.py").write_text(
            "def test_pass(testence_writer):\n    assert 2 + 2 == 4\n"
        )
        if name == "partial":
            (target / "test_missing.py").write_text(
                'import pytest\npytest.skip("synthetic collection fault", allow_module_level=True)\n'
            )
        code, output = run(target, "--testence-runs-root", str(target / "runs"), pinned=False)
        (target / "pytest.log").write_text(output, encoding="utf-8")
        assert code == 0
        (path,) = (target / "runs").iterdir()
        raw = read_pytest_shards(path)
        assert sum(e["kind"] == "collection.skip" for e in raw) == int(name == "partial")
        assert [e["status"] for e in raw if e["kind"] == "test.end"] == ["passed"]
        paths.append(path)
    try:
        compare_variants(*paths)
    except ComparisonError as exc:
        print("pytest module skip refused", str(exc))
    else:
        raise AssertionError("an uncollected module was missed")


def check(cli, baseline, current, expected):
    start = perf_counter()
    result = subprocess.run(
        [cli, "inspect", current, "--compare-variants", baseline, "--json"],
        capture_output=True,
        timeout=90,
        check=False,
    )
    elapsed = (perf_counter() - start) * 1000
    assert result.returncode == expected[0], result.returncode
    delta = json.loads(result.stdout)
    keys = ("retained", "removed", "added", "variant_id_changed", "status_changed")
    assert tuple(delta[k] for k in keys) == expected[1:]
    assert delta["preserved"] == (result.returncode == 0)
    assert delta["diagnostic_only"]
    assert all(c.get("current", {}).get("status") == "passed" for c in delta["changes"])
    return round(elapsed, 2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--full", type=Path)
    args = parser.parse_args()
    partial(args.root)
    if args.full is None:
        return
    module_skip(args.root)
    cli = Path(sys.executable).with_name("testence.exe")
    before = Path("runs/r-20261225-170339-9cb0e8")
    swapped = Path("runs/r-20261225-180133-f3d7fd")
    fixed = Path("runs/r-20261225-182519-4d4754")
    pairs = [
        (before, swapped, (1, 3530, 2, 11, 2, 0)),
        (before, fixed, (0, 3532, 0, 9, 0, 0)),
        (fixed, args.full, (0, 3541, 0, 35, 0, 0)),
    ]
    for mode, n in (("each", 48), ("load", 12)):
        (path,) = (args.root.parent / f"{mode}286" / "runs").iterdir()
        pairs.append((path, path, (0, n, 0, 0, 0, 0)))
    times = {b.name: [] for a, b, expected in pairs}
    for i in range(4):
        for a, b, expected in reversed(pairs) if i % 2 else pairs:
            times[b.name].append(check(cli, a, b, expected))
    for name, values in times.items():
        print(name, values, "median ms", round(median(values), 2))


if __name__ == "__main__":
    main()
