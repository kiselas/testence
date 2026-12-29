"""Materialize the plan and hash the actual test in an isolated copy of S8-474."""

import hashlib
import json
import os
import sys
from pathlib import Path


def copy_test(base):
    src = base / "bench/test_row_count_scan.py"
    source = src.read_text(encoding="utf-8")
    replacements = [
        ("from dataclasses import replace", "import json\nfrom dataclasses import replace"),
        (
            "from testence.contracts import PlanSpec",
            "from testence.contracts import file_digest, load_plan",
        ),
        ("    plan = PlanSpec.from_dict(", "    document = ("),
        (
            "    meta = _TestContract(",
            """    path = tmp_path / "plan.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    plan = load_plan(path)
    assert plan.digest == file_digest(path)
    meta = _TestContract(""",
        ),
        ('test_digest="sha256:" + "a" * 64,', "test_digest=file_digest(__file__),"),
    ]
    for before, after in replacements:
        assert source.count(before) == 1
        source = source.replace(before, after)
    assert (
        source.split("    assert not run.integrity_errors")[1]
        == src.read_text(encoding="utf-8").split("    assert not run.integrity_errors")[1]
    )
    out = base / "fixed/test_row_count_scan.py"
    out.parent.mkdir()
    out.write_bytes(source.encode())
    return out


def digest(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def check(folder, source):
    from testence.assurance import evaluate_attempt

    counts = []
    hashes = set()
    files = sorted(folder.glob("test_bound*/orders/run.jsonl"))
    assert len(files) == 10
    for path in files:
        events = list(map(json.loads, path.read_bytes().splitlines()))[1:-1]
        assert events[0]["kind"] == "test.start" and events[-1]["kind"] == "test.end"
        result = evaluate_attempt(events, events[-1])
        proofs = [e for e in events if e["kind"] == "assertion"]
        assert [e["assertion_id"] for e in proofs] == ["heading", "count", "doc", "state", "sum"]
        assert all(
            e["claim_id"] == "listing"
            and e["oracle_kind"] == "ui"
            and e["outcome"] in ("passed", "failed")
            for e in proofs
        )
        assert result["required_assertions"] == 5
        assert result["observed_required_assertions"] == sum(
            e["outcome"] == "passed" for e in proofs
        )
        if source is None:
            assert result["assurance"] == "unverified"
            assert result["assurance_reasons"] == ["missing or stale proof digests: plan_digest"]
            assert events[0]["plan_digest"] == "unknown"
        else:
            plan = digest(path.parents[1] / "plan.json")
            hashes.add(plan)
            for e in events:
                assert e["plan_digest"] == e["plan"]["digest"] == plan
                assert e["test_digest"] == digest(source)
        counts.append(result["assurance"])
    if source is not None:
        assert len(hashes) == 1 and counts.count("violated") == 8 and counts.count("verified") == 2
    print(folder.name, counts, sorted(hashes), flush=True)


def main(root, rev):
    base = root / rev
    sys.path[:0] = [str(base / "src"), str(base / "bench")]
    import pytest
    import row_count_scan

    import testence

    assert Path(testence.__file__).resolve().parent.parent == base / "src"
    assert Path(row_count_scan.__file__).resolve().parent == base / "bench"
    check(root / f"tmp/counted-{rev}", None)
    path = copy_test(base)
    output = root / f"tmp/fixed-{rev}"
    code = pytest.main(
        [
            "-q",
            str(path),
            "--testence-headless",
            f"--basetemp={output}",
            "-p",
            "no:cacheprovider",
            "--tb=short",
            "-rs",
        ]
    )
    if code:
        raise SystemExit(code)
    check(output, path)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
