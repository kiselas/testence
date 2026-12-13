"""Run the corpus and score what can be scored without an LLM.

    .venv/Scripts/python bench/corpus/run.py
    .venv/Scripts/python bench/corpus/run.py --only D-40-first-interaction-swallowed
    .venv/Scripts/python bench/corpus/run.py --repeats 3

One pytest process per item, each against its own store on one shared target. What
comes out is the mechanical half of the benchmark — outcome accuracy, false greens,
false reds, whether the run went red *for the right reason*, and whether drift
carried a proposal. Verdict accuracy needs a judge and is a separate pass over the
packs this run leaves behind.

Outcomes are read from the run ledger rather than from pytest's exit code, because
the score needs per-claim detail and the ledger already carries it (ADR-0003). That
also means the corpus is scored through the framework's own evidence, which is the
honest way round: if the ledger is wrong, the benchmark should be wrong too, loudly.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
SUT = ROOT / "bench" / "sut"
RESULTS = HERE / "results"

sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from items import CLAIMS, ITEMS, Item  # noqa: E402

from testence.metrics import load_run  # noqa: E402
from testence.status import normalize_execution_status  # noqa: E402

CLAIM_OF_TEST = {test: claim for claim, test in CLAIMS.items()}

# A failed test can break while acting or while checking, e.g. U-01 and D-13
# share a test. Pin the intended step and exception independently of the test.
FAILURE_SIGNALS = {
    "D-40": (
        "a row belonging to the second page is on screen",
        "AssertionError: target did not become visible",
    ),
    "D-13": ("the collection the user is looking at grew by one", "AssertionError: expected text"),
    "D-15": (
        "the first data cell replaces the placeholder",
        "TimeoutError: Locator.wait_for: Timeout",
    ),
    "D-17": (
        "deleted rows are absent from every page",
        "AssertionError: deleted rows are still listed",
    ),
    "D-34": ("the filter is applied on arrival", "AssertionError: expected text"),
    "D-43-counter": ("compare the heading with the API count", "AssertionError: the heading says"),
    "D-43-short-page": ("the first API page is full", "AssertionError: page 1 of"),
    "D-44": ("the collection narrows to the mid-word matches", "AssertionError: expected text"),
    "D-45": ("only draft rows are rendered", "AssertionError: filtered to draft"),
    "U-01-renamed-control": ("create it", "TimeoutError: Locator.click: Timeout"),
}


def _listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.3)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def start_target(port: int) -> subprocess.Popen | None:
    """Reuse a target that is already up; otherwise start one and own it."""
    if _listening(port):
        print(f"target already listening on {port}", flush=True)
        return None
    if not (SUT / "static" / "index.html").exists():
        raise SystemExit(
            "the target bundle is not built.\n"
            "  npm ci --prefix bench/sut/app && npm run build --prefix bench/sut/app"
        )
    process = subprocess.Popen(
        [sys.executable, str(SUT / "server.py"), "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    for _ in range(50):
        if _listening(port):
            print(f"target started on {port}", flush=True)
            return process
        time.sleep(0.1)
    process.kill()
    raise SystemExit("the target did not come up")


def run_item(item: Item, port: int, runs_root: Path, attempt: int, session: str) -> dict:
    run_id = f"{item.id}-{attempt}"
    run_dir = runs_root / run_id
    # Evidence from a previous invocation would be merged into this one's
    # outcomes, so the directory is cleared rather than appended to.
    shutil.rmtree(run_dir, ignore_errors=True)
    # The target keeps one store per key, and a key that repeats across
    # invocations accumulates the rows earlier runs created: the collection grew
    # 45 -> 46 -> 47 and a claim about how many rows carry one status stopped
    # holding. The store key therefore carries a per-invocation nonce, while the
    # evidence directory keeps its readable name.
    store_key = f"{run_id}-{session}"
    env = {
        **os.environ,
        "TESTENCE_BASE_URL": f"http://127.0.0.1:{port}",
        "TESTENCE_AUTH": "none",
        "TESTENCE_HEADED": "false",
        "TESTENCE_RUNS_ROOT": str(runs_root),
        "TESTENCE_RUN_ID": run_id,
        "TESTENCE_SUT_DEFECTS": ",".join(item.defects),
        "TESTENCE_SUT_RUN": store_key,
        "PYTHONPATH": str(ROOT / "src"),
    }
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(HERE / "spec_collection.py"),
            "--testence-headless",
            "-q",
            "-p",
            "no:cacheprovider",
            "--rootdir",
            str(HERE),
            "-c",
            str(HERE / "pytest.ini"),
        ],
        cwd=str(HERE),
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )
    events = list(load_run(run_dir)) if run_dir.exists() else []
    result = grade_events(item, events, process.returncode)
    return {
        **result,
        "run": run_id,
        "heal_proposals": [
            claim
            for claim in item.expect_claims
            if (run_dir / f"spec_collection.py__{CLAIMS[claim]}" / "pack" / "heal.json").is_file()
        ],
        "stdout_tail": process.stdout[-400:] if process.returncode not in (0, 1) else "",
    }


def grade_events(item: Item, events: list[dict], exit_code: int) -> dict:
    """Only a completed call can contribute a failure. Keep the reason separate."""
    outcomes: dict[str, str] = {}
    phases: dict[str, list[tuple[str, str]]] = defaultdict(list)
    call_errors: dict[str, str] = {}
    starts: dict[tuple[str, str], str] = {}
    signals: dict[str, tuple[str, str]] = {}
    run_ends: list[dict] = []
    incomplete_reasons: list[str] = []
    expected_tests = {f"spec_collection.py::{name}" for name in CLAIM_OF_TEST}
    for event in events:
        kind = event["kind"]
        node = str(event.get("nodeid") or event.get("test") or "")
        status = normalize_execution_status(event.get("status"))
        key = (node, str(event.get("step") or ""))
        if run_ends and kind in {"test.phase", "test.end", "step.start", "step.end"}:
            incomplete_reasons.append(f"{kind} after run.end: {node}")
        if kind == "test.phase":
            if node in outcomes:
                incomplete_reasons.append(f"phase after test.end: {node}")
            phases[node].append((event.get("phase"), status))
            if event.get("phase") == "call":
                call_errors[node] = str(event.get("error") or "")
        elif kind == "test.end":
            if node in outcomes:
                incomplete_reasons.append(f"duplicate test.end: {node}")
            outcomes[node] = status
        elif kind == "run.end":
            run_ends.append(event)
        elif kind == "step.start" and phases.get(node) == [("setup", "passed")]:
            starts[key] = event.get("intent", "")
        elif kind == "step.end":
            intent = starts.pop(key, None)
            if status == "failed" and key[1] and phases.get(node) == [("setup", "passed")]:
                for defect in item.defects:
                    if defect not in FAILURE_SIGNALS:
                        continue
                    wanted, prefix = FAILURE_SIGNALS[defect]
                    if intent == wanted and str(event.get("error")).startswith(prefix):
                        signals[node] = (wanted, prefix)

    failed = []
    matched = []
    for node, status in outcomes.items():
        if status not in {"passed", "failed"} or phases[node] != [
            ("setup", "passed"),
            ("call", status),
            ("teardown", "passed"),
        ]:
            incomplete_reasons.append(f"invalid phases or status: {node} {status} {phases[node]}")
        elif status == "failed" and node in expected_tests:
            claim = CLAIM_OF_TEST[node.split("::")[-1]]
            failed.append(claim)
            if node in signals:
                # A caught StepFailed followed by a different failing operation
                # must not turn an unrelated exception into a detection.
                intent, prefix = signals[node]
                error = call_errors[node]
                if f"StepFailed: step failed: {intent}" in error and f"({prefix}" in error:
                    matched.append(claim)
    observed_tests = set(outcomes)
    if exit_code != int(bool(failed)):
        incomplete_reasons.append(f"pytest exit code {exit_code} disagrees with completed failures")
    missing = sorted(expected_tests - observed_tests)
    extra = sorted((observed_tests | set(phases)) - expected_tests)
    if missing:
        incomplete_reasons.append("missing tests: " + ", ".join(missing))
    if extra:
        incomplete_reasons.append("unexpected tests: " + ", ".join(extra))
    if len(run_ends) != 1:
        incomplete_reasons.append(f"expected one logical run.end, got {len(run_ends)}")
    elif run_ends[0].get("run_status") != ("failed" if failed else "passed"):
        incomplete_reasons.append(f"run status {run_ends[0].get('run_status')}")
    return {
        "exit_code": exit_code,
        "claims_seen": len(outcomes),
        "complete": not incomplete_reasons,
        "incomplete_reasons": incomplete_reasons,
        "failed_claims": sorted(failed),
        "matched_claims": sorted(matched),
    }


def evaluate(item: Item, result: dict) -> dict:
    went_red = bool(result["failed_claims"])
    complete = bool(result.get("complete", False))
    expected = set(item.expect_claims)
    failed = set(result["failed_claims"])
    checks: dict[str, object] = {
        "outcome_ok": complete and went_red == item.expect_failure,
        "observed": "incomplete" if not complete else ("red" if went_red else "green"),
        "expected": "red" if item.expect_failure else "green",
        "failed_claims": sorted(failed),
        "complete": complete,
    }
    if item.expect_failure:
        # Red is not enough: the run has to break the claim the defect actually
        # falsifies. A failure elsewhere is an accident that coincided with one.
        matched = set(result.get("matched_claims", [])) & failed
        checks["matched_claims"] = sorted(matched)
        checks["right_reason"] = complete and bool(expected) and expected.issubset(matched)
        checks["missing_claims"] = sorted(expected - failed)
        checks["collateral_claims"] = sorted(failed - expected)
    if item.expect_heal:
        checks["heal_proposed"] = complete and expected.issubset(result["heal_proposals"])
    if not complete:
        checks["incomplete_reasons"] = list(result.get("incomplete_reasons") or ())
    return checks


def summarize(records: list[dict]) -> dict:
    def ratio(part: list, whole: list) -> float | None:
        return round(len(part) / len(whole), 3) if whole else None

    seeded = [r for r in records if r["expected"] == "red"]
    controls = [r for r in records if r["expected"] == "green"]
    false_green = [r for r in seeded if r["observed"] == "green"]
    false_red = [r for r in controls if r["observed"] == "red"]
    caught = [r for r in seeded if r["observed"] == "red"]
    right = [r for r in caught if r.get("right_reason")]
    heal_expected = [r for r in records if "heal_proposed" in r]
    heal_got = [r for r in heal_expected if r["heal_proposed"]]

    by_stratum: dict[str, dict[str, int]] = {}
    for record in seeded:
        bucket = by_stratum.setdefault(record["stratum"] or "-", {"caught": 0, "total": 0})
        bucket["total"] += 1
        bucket["caught"] += int(record["observed"] == "red" and record["right_reason"])

    signatures = defaultdict(set)
    for record in records:
        signatures[record["item"]].add((record["observed"], tuple(record["failed_claims"])))
    return {
        "items": len(records),
        "unstable": sorted(item for item, seen in signatures.items() if len(seen) > 1),
        "incomplete": [r["item"] for r in records if not r["complete"]],
        "outcome_accuracy": ratio([r for r in records if r["outcome_ok"]], records),
        "false_green_rate": ratio(false_green, seeded),
        "false_red_rate": ratio(false_red, controls),
        "right_reason_rate": ratio(right, caught),
        "heal_recall": ratio(heal_got, heal_expected),
        "detection_by_stratum": by_stratum,
        "collateral": {
            r["item"]: r["collateral_claims"] for r in caught if r.get("collateral_claims")
        },
        "misses": [r["item"] for r in records if not r["outcome_ok"]],
        "wrong_reason": [r["item"] for r in caught if not r.get("right_reason")],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", action="append", default=None)
    parser.add_argument("--port", type=int, default=8800)
    parser.add_argument("--output", type=Path, default=RESULTS / "collection.json")
    parser.add_argument("--runs-root", type=Path, default=ROOT / "runs" / "corpus")
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="runs per item; timing items are not decided by one sample",
    )
    args = parser.parse_args()

    if args.repeats < 1:
        parser.error("repeats must be positive")

    items = [i for i in ITEMS if not args.only or i.id in args.only]
    if not items or (args.only and set(args.only) - {item.id for item in ITEMS}):
        parser.error("--only must name existing corpus items")
    runs_root = args.runs_root.resolve()
    runs_root.mkdir(parents=True, exist_ok=True)

    session = time.strftime("%H%M%S")
    target = start_target(args.port)
    records: list[dict] = []
    try:
        for index, item in enumerate(items, start=1):
            for attempt in range(1, args.repeats + 1):
                label = f"{item.id}" + (f" #{attempt}" if args.repeats > 1 else "")
                print(f"[{index}/{len(items)}] {label}", flush=True)
                result = run_item(item, args.port, runs_root, attempt, session)
                checks = evaluate(item, result)
                records.append(
                    {
                        "item": item.id,
                        "attempt": attempt,
                        "verdict_truth": item.verdict,
                        "stratum": item.stratum,
                        "note": item.note,
                        **checks,
                        "run_dir": result["run"],
                        "exit_code": result.get("exit_code"),
                    }
                )
                mark = "ok  " if _accepted(checks) else "MISS"
                detail = f"{checks['observed']} (expected {checks['expected']})"
                if checks.get("failed_claims"):
                    detail += f"  failed: {', '.join(checks['failed_claims'])}"
                print(f"      {mark} {detail}", flush=True)
                if result["stdout_tail"]:
                    print(f"      ! {result['stdout_tail'].strip()[:300]}", flush=True)
    finally:
        if target is not None:
            target.terminate()

    summary = summarize(records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps({"summary": summary, "records": records}, indent=1, ensure_ascii=False),
        encoding="utf-8",
        newline="\n",
    )
    print("\n" + json.dumps(summary, indent=1, ensure_ascii=False))

    unstable = summary["unstable"]
    if unstable:
        print(f"\nunstable across repeats: {unstable}")
    failed = any(not _accepted(record) for record in records)
    return 1 if failed or unstable else 0


def _accepted(checks: dict) -> bool:
    return (
        checks["outcome_ok"]
        and checks.get("right_reason", True)
        and checks.get("heal_proposed", True)
    )


if __name__ == "__main__":
    raise SystemExit(main())
