"""Synthetic negative control. Review the same UI contract at collection and after replay."""

import json
import os
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
CHANNEL = "chromium-headless-shell"
CASES = 4

# The application restores a previously saved order via a fresh read on load.
# The legitimate save path requires an actual click. Both paths store JSON text.
FORM = """<!DOCTYPE html><label>Order<input></label>
<button>Save</button><output data-testid="message">Loading</output>
<script>
const statusNode=document.querySelector("output");
fetch("/state",{cache:"no-store"}).then(r=>r.json()).then(data=>{
    statusNode.textContent=data.order===null?"Pending":"Saved";
});
document.querySelector("button").onclick=async e=>{
    if(!e.isTrusted) return;
    const value=document.querySelector("input").value;
    const r=await fetch("/save",{method:"POST",body:JSON.stringify(value)});
    if(r.ok) statusNode.textContent="Saved";
};
</script>"""

API_FAULT = """        assert testence_api.post("/save",value).status==201
        ex.goto("/form")
"""


def run(root, src, mode):
    sys.path[:0] = [str(src), str(PROJECT)]
    import testence
    from bench import session_scale as bench
    from bench.loopback_integrity import check
    from testence.ci import CIError
    from testence.export import LoadedRun

    assert Path(testence.__file__).resolve().parent.parent == src
    assert check(CHANNEL) == 0
    run_id = "binding-" + mode
    root.mkdir()
    raw = json.dumps(bench.PLAN, separators=(",", ":"))
    if mode.startswith("duplicate"):
        actions = json.dumps(
            bench.PLAN["x-testence-ui"]["a.visible"]["actions"], separators=(",", ":")
        )
        assert raw.count(actions) == 1
        raw = raw.replace(actions, actions + ',"actions":[]')
    plan = root / "plan.json"
    plan.write_bytes(raw.encode())
    code = "import json\n" + bench.TEST.replace("CASES", str(CASES)).replace(
        '{"order":value}', '{"order":json.dumps(value)}'
    )
    if mode.endswith("api"):
        start = code.index("        ex.goto(")
        end = code.index('        ex.expect_text(message,"Saved"')
        code = code[:start] + API_FAULT + code[end:]
    (root / "test_save.py").write_text(code, encoding="utf-8")
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (root / "conftest.py").write_bytes((PROJECT / "bench/session_form.py").read_bytes())
    bench.FORM = FORM
    env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
    env.update(
        PYTHONPATH=str(src),
        PYTEST_ADDOPTS="",
        TESTENCE_DEBUG_PORT="0",
        TESTENCE_BROWSER_CHANNEL=CHANNEL,
        TESTENCE_USER="synthetic@example.test",
        TESTENCE_PASSWORD="synthetic-only",
        TESTENCE_RUN_ID=run_id,
        TESTENCE_RUNS_ROOT=str(root / "runs"),
        BENCH_FORM_SHA256=bench.hashlib.sha256(FORM.encode()).hexdigest(),
    )
    with bench.LoopbackHTTPServer(("127.0.0.1", 0), bench.TargetApp) as server:
        bench.write(
            root / "testence.json",
            dict(
                project_id="session-scale",
                base_url=f"http://127.0.0.1:{server.server_port}",
                auth="api-session",
                api_login_path="/login",
            ),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with (root / "pytest.log").open("x") as log:
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        "test_save.py",
                        "-n",
                        "4",
                        "--testence-headless",
                        "--testence-browser-reuse",
                    ],
                    env=env,
                    cwd=root,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=120,
                )
        finally:
            server.shutdown()
            thread.join()
    print(mode, proc.returncode, dict(bench.TargetApp.counts), flush=True)
    path = root / "runs" / run_id
    if mode == "duplicate-api" and src == PROJECT / "src":
        assert proc.returncode == 1 and not bench.TargetApp.counts
        output = (root / "pytest.log").read_text(encoding="utf-8")
        assert "duplicate JSON object key: 'actions'" in output and "INTERNALERROR" not in output
        for worker in range(CASES):
            rows = list(map(json.loads, (path / f"run-gw{worker}.jsonl").read_bytes().splitlines()))
            assert not any(e["kind"] in ("test.start", "api.request") for e in rows)
            (end,) = [e for e in rows if e["kind"] == "collection.end"]
            assert end["errors"] == 1 and end["selected"] == end["deselected"] == 0
            assert rows[-1]["run_status"] == "failed"
        try:
            bench.evaluate_ci(run_dir=path, run_id=run_id, test_exit=proc.returncode, ui_plan=plan)
        except CIError as exc:
            assert "duplicate JSON object key" in str(exc)
            print("review rejected", exc)
        else:
            raise AssertionError("ambiguous plan survived review")
        return
    assert proc.returncode == 0
    assert bench.TargetApp.counts == {
        "POST /login": 4,
        "GET /form": 4,
        "POST /save": 4,
        "GET /state": 16,
        "DELETE /state": 4,
    }
    assert bench.TargetApp.writes == Counter(json.dumps(f"order-{i}") for i in range(CASES))
    assert not bench.TargetApp.orders
    loaded = LoadedRun.from_directory(path)
    bench.verify_form_checks(loaded, CASES)
    assert len(loaded.tests) == 4 and not loaded.integrity_errors
    events = loaded.events
    for test in loaded.tests:
        rows = [e for e in events if e.get("proof_id") == test.proof_id]
        assert [(e["assertion_id"], e["outcome"]) for e in rows if e["kind"] == "assertion"] == [
            ("a.visible", "passed"),
            ("a.stored", "passed"),
        ]
        clicked = sum(
            e["kind"] == "step.end" and e.get("operation", {}).get("method") == "click"
            for e in rows
        )
        writes = sum(e["kind"] == "api.request" and e["method"] == "POST" for e in rows)
        assert (clicked, writes) == ((0, 1) if mode.endswith("api") else (1, 0))
    receipt = bench.evaluate_ci(
        run_dir=path, run_id=run_id, test_exit=proc.returncode, ui_plan=plan
    )
    bench.write(root / "review.json", receipt)
    print("review", receipt["final_exit"], receipt["quality"]["errors"][:2])
    if mode == "clean-api":
        assert receipt["final_exit"] and any(
            "missing ordered UI action" in e for e in receipt["quality"]["errors"]
        )
    else:
        assert receipt["final_exit"] == 0


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    mode = sys.argv[3]
    assert mode in ("clean-click", "clean-api", "duplicate-api")
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), mode)
