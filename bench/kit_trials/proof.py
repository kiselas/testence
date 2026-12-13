"""Replay restricted kit actions through three fresh proof phases.

Usage: python proof.py OUTPUT_DIR BASE_URL ACTIONS_JSON
The action grammar is enforced again at the point of use.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import time
import traceback
import uuid
from pathlib import Path
from xml.etree import ElementTree

from actions import validate
from cases import CASES

from testence.application import inspect_run
from testence.cli import main as cli_main
from testence.export._model import LoadedRun
from testence.metrics import load_run


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cli_main([*(str(arg) for arg in args), "--json"])
    if rc:
        raise RuntimeError(f"CLI {args}: exit {rc}: {out.getvalue()}")
    return json.loads(out.getvalue())


def generate(project, url, selected, actions):
    project.mkdir(parents=True, exist_ok=False)
    (project / "tests").mkdir()
    (project / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    checks = [{"id": c["id"], "type": "http", "path": c["path"]} for c in selected]
    write_json(
        project / "testence.json",
        {
            "base_url": url,
            "project_id": "kits",
            "auth": "none",
            "readiness": {
                "schema": "testence/readiness/1",
                "checks": checks,
                "scenarios": {c["id"]: [c["id"]] for c in selected},
            },
        },
    )
    plan = {
        "schema": "testence/planspec/2",
        "project_id": "kits",
        "id": "kits.ui",
        "title": "Kit UI results",
        "claims": [
            {"id": c["id"] + ".result", "statement": c["task"], "oracles": ["ui"], "required": True}
            for c in selected
        ],
        "assertions": [
            {
                "id": "a." + c["id"],
                "claim_id": c["id"] + ".result",
                "oracle": "ui",
                "required": True,
                "expected": c["expected"],
            }
            for c in selected
        ],
        "scenarios": [
            {
                "id": c["id"],
                "title": c["task"],
                "claims": [c["id"] + ".result"],
                "risk": "Result is stale",
            }
            for c in selected
        ],
    }
    write_json(project / "plan.json", plan)
    for case in selected:
        cid = case["id"]
        source = f"""import os
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pytest
from testence.engine import Target
from testence.kits import angular_material, antd, koobiq, mui, vue

PLAN = str(Path(__file__).resolve().parents[1] / "plan.json")

@pytest.mark.testence(plan=PLAN, case_id={cid!r}, claims={[cid + ".result"]!r})
def test_{cid}(ex):
    path = {case["path"]!r}
    if os.environ.get("KIT_PROOF_PHASE") == "defect":
        parts = urlsplit(path)
        path = urlunsplit((parts.scheme, parts.netloc, parts.path,
                           urlencode([*parse_qsl(parts.query, keep_blank_values=True), ("stale", "1")]),
                           parts.fragment))
    ex.goto(path, intent="Open {cid}")
"""
        source += "".join("    " + line + "\n" for line in validate(actions[cid]))
        source += f"""    ex.expect_visible(Target("text", {case["expected"]!r}, exact=True,
                             within=Target("css", {case["scope"]!r})),
                      intent="Result for {cid}", claim_id={cid + ".result"!r},
                      assertion_id={"a." + cid!r})
"""
        (project / "tests" / f"test_{cid}.py").write_text(source, encoding="utf-8")


def run_phase(output, project, url, selected, phase):
    run_id = f"kits-{phase}-{uuid.uuid4().hex[:12]}"
    junit = output / f"{run_id}.xml"
    log = output / f"{run_id}.log"
    env = dict(
        os.environ,
        TESTENCE_BASE_URL=url,
        TESTENCE_PROJECT_ID="kits",
        TESTENCE_RUN_ID=run_id,
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_AUTH="none",
        KIT_PROOF_PHASE=phase,
    )
    command = [
        sys.executable,
        "-m",
        "pytest",
        "tests",
        "-q",
        "--testence-headless",
        "--testence-browser-reuse",
        "--testence-runs-root",
        str(output / "runs"),
        f"--junitxml={junit}",
    ]
    row = {
        "run_id": run_id,
        "phase": phase,
        "command": command,
        "log": str(log),
        "junit": str(junit),
        "run_dir": str(output / "runs" / run_id),
        "ok": False,
        "cases": {},
        "errors": [],
    }
    started = time.perf_counter()
    try:
        with log.open("w", encoding="utf-8") as stream:
            proc = subprocess.run(
                command,
                cwd=project,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=600,
                check=False,
            )
        row["returncode"] = proc.returncode
    except Exception as exc:
        row["errors"].append(f"pytest: {type(exc).__name__}: {exc}")
    row["seconds"] = round(time.perf_counter() - started, 3)
    defect = phase == "defect"
    expected_ids = {c["id"] for c in selected}
    try:
        report = inspect_run(row["run_dir"])
        events = load_run(Path(row["run_dir"]))
        loaded = LoadedRun.from_events(events, Path(row["run_dir"]))
        row["inspection"] = report
        if (
            report["run_id"] != run_id
            or report["tests"] != len(selected)
            or report["assurance"] != {"violated" if defect else "verified": len(selected)}
            or report["execution"] != {"failed" if defect else "passed": len(selected)}
            or report["integrity_errors"]
            or report["reruns"]
        ):
            row["errors"].append("inspect_run summary does not match expected phase")
        tests = list(ElementTree.parse(junit).iter("testcase"))
        names = [t.get("name", "") for t in tests]
        if len(names) != len(expected_ids) or set(names) != {f"test_{x}" for x in expected_ids}:
            row["errors"].append("JUnit test inventory mismatch")
        if row.get("returncode") != int(defect):
            row["errors"].append("pytest exit code mismatch")
        for cid in sorted(expected_ids):
            matches = [t for t in tests if t.get("name") == f"test_{cid}"]
            ledger = [t for t in loaded.tests if t.case_id == cid]
            assertions = [
                e for e in events if e.get("kind") == "assertion" and e.get("case_id") == cid
            ]
            errors = []
            if len(matches) != 1:
                errors.append("JUnit case missing or duplicated")
            else:
                test = matches[0]
                failure = test.find("failure")
                if test.find("error") is not None or test.find("skipped") is not None:
                    errors.append("JUnit error or skipped")
                if defect:
                    if failure is None or f"Result for {cid}:" not in failure.get("message", ""):
                        errors.append("JUnit did not fail at the intended result step")
                elif failure is not None:
                    errors.append("JUnit failed")
            if (
                len(ledger) != 1
                or ledger[0].plan_id != "kits.ui"
                or ledger[0].claim_ids != (cid + ".result",)
                or ledger[0].assurance != ("violated" if defect else "verified")
                or ledger[0].status != ("failed" if defect else "passed")
            ):
                errors.append("ledger case binding or status mismatch")
            if (
                len(assertions) != 1
                or assertions[0].get("assertion_id") != "a." + cid
                or assertions[0].get("claim_id") != cid + ".result"
                or assertions[0].get("oracle_kind") != "ui"
                or assertions[0].get("outcome") != ("failed" if defect else "passed")
            ):
                errors.append("ledger assertion binding or outcome mismatch")
            row["cases"][cid] = {"ok": not errors, "errors": errors}
    except Exception as exc:
        row["errors"].append(f"inspection: {type(exc).__name__}: {exc}")
    row["ok"] = (
        not row["errors"]
        and len(row["cases"]) == len(selected)
        and all(case["ok"] for case in row["cases"].values())
    )
    return row


def main():
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    output, url, action_path = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    result = {"ok": False, "cases": {}, "runs": [], "errors": []}
    started = time.perf_counter()
    try:
        actions = json.loads(action_path.read_text(encoding="utf-8"))
        catalog = {case["id"]: case for case in CASES}
        if (
            not isinstance(actions, dict)
            or not actions
            or set(actions) - set(catalog)
            or any(
                not isinstance(lines, list) or not all(isinstance(s, str) for s in lines)
                for lines in actions.values()
            )
        ):
            raise ValueError("actions must be a nonempty object of known IDs to lists of strings")
        selected = [case for case in CASES if case["id"] in actions]
        result["cases"] = {c["id"]: {"ok": False, "phases": {}} for c in selected}
        project = output / "project"
        generate(project, url, selected, actions)
        result["validate"] = cli("plan", "validate", project / "plan.json")
        result["prepare"] = cli("plan", "prepare", project / "plan.json", "--project", project)
        if not result["validate"].get("valid") or result["prepare"].get("status") != "ready":
            raise RuntimeError("plan validation or preparation failed")
        for phase in ("healthy", "defect", "restored"):
            row = run_phase(output, project, url, selected, phase)
            result["runs"].append(row)
            for cid in result["cases"]:
                result["cases"][cid]["phases"][phase] = row["cases"].get(
                    cid, {"ok": False, "errors": row["errors"]}
                )
            write_json(output / "result.json", result)
        for case in result["cases"].values():
            case["ok"] = all(p["ok"] for p in case["phases"].values())
        result["ok"] = all(row["ok"] for row in result["runs"])
    except Exception as exc:
        result["errors"].append(f"{type(exc).__name__}: {exc}")
        result["traceback"] = traceback.format_exc()
    result["seconds"] = round(time.perf_counter() - started, 3)
    write_json(output / "result.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
