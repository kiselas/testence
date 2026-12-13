"""Prove generated actions on the synthetic Vue and Angular forms from the audit."""

import contextlib
import io
import json
import os
import subprocess
import sys
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from testence.application import inspect_run
from testence.cli import main

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "matrix"))
from run import Stand  # noqa: E402


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = main([str(a) for a in args] + ["--json"])
    if rc:
        raise RuntimeError(f"{args[0]} failed ({rc}): {out.getvalue()}")
    return json.loads(out.getvalue())


def exercise(server, root, framework):
    project = root / framework
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    url = f"http://127.0.0.1:{server.server_port}"
    server.phase = "healthy"
    route = f"/?framework={framework}"
    (project / "testence.json").write_text(
        json.dumps(
            {
                "base_url": url,
                "project_id": framework,
                "auth": "none",
                "readiness": {
                    "schema": "testence/readiness/1",
                    "checks": [{"id": "page", "type": "http", "path": route}],
                    "scenarios": {"case-1": ["page"]},
                },
            }
        ),
        encoding="utf-8",
    )
    cases = project / "cases.md"
    cases.write_text(
        f"""# Save a name

## Case 1 — Save a name

1. Open `{route}`
2. Type "edge-42" into the Name field.
3. Click "Save".

Expected: Saved edge-42
""",
        encoding="utf-8",
    )
    plan = project / "plan.json"
    args = (
        "plan",
        "skeleton",
        cases,
        "--plan",
        plan,
        "--tests",
        project / "tests",
        "--root",
        project,
    )
    before = cli(*args)
    assert cli("plan", "validate", plan)["valid"]
    assert cli("plan", "prepare", plan, "--project", project)["status"] == "ready"
    original = plan.read_bytes()
    path = Path(before["cases"][0]["test"])
    source = path.read_text(encoding="utf-8")
    target = project / "map.json"
    target.write_text(json.dumps(cli("explore", route, "--project", project)), encoding="utf-8")
    after = cli(*args, "--snapshot", target)
    assert len(after["cases"][0]["suggested_actions"]) == 2 and plan.read_bytes() == original
    assert after["cases"][0]["assertions_to_review"] == [
        {
            "claim_id": "cases.case-1.expected-1",
            "assertion_id": "assert.case-1.expected-1",
            "expected": "Saved edge-42",
        }
    ]
    generated = path.read_text(encoding="utf-8")
    (project / "generated.txt").write_text(generated, encoding="utf-8")
    assert generated.count("TODO(") == source.count("TODO(") - 2
    # Deliberate author decision for this specific UI claim, independent of discovery.
    assert json.loads(original)["assertions"][0]["expected"] == "Saved edge-42"
    placeholder = 'TODO("Saved edge-42")'
    assert generated.count(placeholder) == 1
    path.write_text(
        generated.replace(
            placeholder, 'Target("text", "Saved edge-42", exact=True, within=Target("css", "main"))'
        ),
        encoding="utf-8",
    )
    results = []
    for phase in ("healthy", "defect", "restored"):
        server.phase = phase
        run_id = f"form-{framework}-{phase}"
        start = time.perf_counter()
        env = dict(
            os.environ,
            TESTENCE_BASE_URL=url,
            TESTENCE_RUN_ID=run_id,
            TESTENCE_DEBUG_PORT="0",
            TESTENCE_PROJECT_ID=framework,
            TESTENCE_AUTH="none",
        )
        with (project / f"{phase}.log").open("w") as log:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    str(path),
                    "-q",
                    "--testence-headless",
                    "--testence-runs-root",
                    str(project / "runs"),
                ],
                cwd=project,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=120,
            )
        elapsed = round(time.perf_counter() - start, 2)
        report = inspect_run(project / "runs" / run_id)
        defect = phase == "defect"
        expected = {"violated" if defect else "verified": 1}
        assert (
            proc.returncode == int(defect)
            and report["assurance"] == expected
            and not report["integrity_errors"]
        ), run_id
        if defect:
            assert "case 1 expected 1: Saved edge-42" in (project / f"{phase}.log").read_text(
                encoding="utf-8", errors="replace"
            )
        results.append(dict(run_id=run_id, seconds=elapsed, assurance=report["assurance"]))
        print(results[-1], flush=True)
    return results


if __name__ == "__main__":
    dist = Path(sys.argv[1]).resolve()
    root = Path(sys.argv[2]).resolve()
    root.mkdir()
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Stand, directory=str(dist))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            rows = [exercise(server, root, framework) for framework in ("vue", "angular")]
            (root / "result.json").write_text(json.dumps(rows, indent=2))
        finally:
            server.shutdown()
