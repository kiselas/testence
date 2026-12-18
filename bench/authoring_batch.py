"""Synthetic batch preparation and deterministic proof. No agent or model timings."""

from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from testence.authoring_batch import batch  # noqa: E402
from testence.ci import evaluate_ci  # noqa: E402
from testence.contracts import load_plan  # noqa: E402
from testence.export import LoadedRun  # noqa: E402
from testence.loopback import LoopbackHTTPServer  # noqa: E402
from testence.metrics import load_run  # noqa: E402
from testence.readiness import prepare_plan  # noqa: E402

# A priori synthetic inputs and literal expected UI text, separate from the page code.
SCREENS = {
    "names": (
        "Name",
        "Normalize",
        ["Alex", "Bill", "Cleo", "Dana"],
        ["ALEX", "BILL", "CLEO", "DANA"],
    ),
    "access": (
        "Account",
        "Sign in",
        ["guest", "owner", "banned", "admin"],
        ["Denied", "Allowed", "Denied", "Allowed"],
    ),
    "orders": (
        "Order",
        "Open",
        ["17", "18", "19", "20"],
        ["Order 17", "Order 18", "Order 19", "Order 20"],
    ),
    "price": ("Units", "Calculate", ["1", "2", "3", "4"], ["5 EUR", "10 EUR", "15 EUR", "20 EUR"]),
    "refresh": ("Revision", "Refresh", ["1", "2", "3", "4"], ["v1", "v2", "v3", "v4"]),
    "notes": ("Note", "Save", ["A", "B", "C", "D"], ["Saved A", "Saved B", "Saved C", "Saved D"]),
}
BEHAVIOR = {
    "names": "v.toUpperCase()",
    "access": "['admin','owner'].includes(v) ? 'Allowed' : 'Denied'",
    "orders": "'Order '+v",
    "price": "Number(v)*5+' EUR'",
    "refresh": "'v'+v",
    "notes": "'Saved '+v",
}


class Stand(BaseHTTPRequestHandler):
    saved = set()
    lose_writes = False
    stale = False
    writes = []

    def log_message(self, *args):
        pass

    def send(self, status, data=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.writes.append(self.path)
        if not self.lose_writes:
            self.saved.add(self.path)
        self.send(201, b"{}")

    def do_DELETE(self):
        self.saved.discard(self.path)
        self.send(204)

    def do_GET(self):
        if self.path.startswith("/state/api/notes/"):
            key = self.path.removeprefix("/state")
            state = {"found": key in self.saved}
            if state["found"]:
                state["note"] = key.split("/")[-1]
            self.send(200, json.dumps(state).encode())
            return
        if self.path in self.saved:
            self.send(200, json.dumps({"note": self.path.split("/")[-1]}).encode())
            return
        screen = self.path[1:].partition("?")[0]
        if screen not in SCREENS:
            self.send(404)
            return
        label, button, _, _ = SCREENS[screen]
        extra = "<aside><button>Open</button></aside>" if screen == "orders" else ""
        save = "await fetch('/api/notes/'+v,{method:'POST'});" if screen == "notes" else ""
        page = f"""<!doctype html><title>{screen}</title><main data-testid="{screen}">
        <h1>{screen}</h1><label>{label}<input></label><button>{button}</button>
        <output data-testid="result">v0</output></main>{extra}
        <script>document.querySelector('main button').onclick=async()=>{{
          const v=document.querySelector('input').value;
          {save}
          if (!{json.dumps(self.stale)}) document.querySelector('output').textContent={BEHAVIOR[screen]};
        }}</script>"""
        self.send(200, page.encode(), "text/html")


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def project(root, url):
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    claims, assertions, scenarios, groups, rules = [], [], [], {}, {}
    source = """import pytest
from testence.engine import Target
from testence.oracle import ExpectedState
"""
    for screen, (label, button, inputs, outputs) in SCREENS.items():
        cases = []
        for i, (value, expected) in enumerate(zip(inputs, outputs, strict=True), 1):
            cid = f"{screen}{i}"
            ui = f"{cid}.ui"
            bound = [ui]
            claims.append(dict(id=ui, statement=f"Show {expected}", oracles=["ui"]))
            assertions.append(dict(id=f"a.{ui}", claim_id=ui, oracle="ui", expected=expected))
            if screen == "notes":
                api = f"{cid}.stored"
                bound.append(api)
                claims.append(dict(id=api, statement=f"Store {value}", oracles=["api"]))
                assertions.append(dict(id=f"a.{api}", claim_id=api, oracle="api", expected=value))
            scenarios.append(dict(id=cid, title=cid, claims=bound))
            actions = [dict(role="textbox", name=label), dict(role="button", name=button)]
            cases.append(
                dict(
                    case_id=cid,
                    node=f"test_screens.py::test_{cid}",
                    precondition=f"Input {value}",
                    actions=actions,
                    cleanup="delete note and check 404" if screen == "notes" else "close context",
                )
            )
            scope = ",within=Target('role','main')" if screen == "orders" else ""
            suffix = " within=(role='main')" if screen == "orders" else ""
            rules["a." + ui] = {
                "check": "expect_text",
                "target": "testid='result'",
                "actions": [
                    {"method": "fill", "target": f"role='textbox' name='{label}'"},
                    {"method": "click", "target": f"role='button' name='{button}'{suffix}"},
                ],
            }
            source += f"""
@pytest.mark.testence(plan="plan.json",case_id={cid!r},claims={bound!r})
def test_{cid}(ex{",testence_api" if screen == "notes" else ""}):
    ex.goto('/{screen}')
    ex.fill(Target('role','textbox',name={label!r}),{value!r})
"""
            body = f"""ex.click(Target('role','button',name={button!r}{scope}))
ex.expect_text(Target('testid','result'),{expected!r},intent='Result for {cid}',
               assertion_id='a.{ui}',claim_id='{ui}')"""
            if screen == "notes":
                source += (
                    f"""    path='/api/notes/{value}'
    assert testence_api.get_fresh(path).status==404
    try:
        """
                    + body.replace("\n", "\n        ")
                    + f"""
        ex.verify_state('stored note',lambda:testence_api.get_fresh('/state'+path),
            ExpectedState.fields('persisted note',{{'found':True,'note':{value!r}}}),
            assertion_id='a.{api}',claim_id='{api}')
    finally:
        assert testence_api.delete(path).status==204
        assert testence_api.get_fresh(path).status==404
"""
                )
            else:
                source += "    " + body.replace("\n", "\n    ") + "\n"
        groups[screen] = dict(
            screen="/" + screen,
            role="guest",
            state="empty",
            build="synthetic-1",
            marker=screen,
            cases=cases,
        )
    write(
        root / "plan.json",
        {
            "schema": "testence/planspec/2",
            "id": "screens",
            "title": "Screen checks",
            "project_id": "screens",
            "claims": claims,
            "assertions": assertions,
            "scenarios": scenarios,
            "x-testence-ui": rules,
        },
    )
    write(
        root / "testence.json",
        {
            "base_url": url,
            "project_id": "screens",
            "auth": "none",
            "timeout_ms": 5000,
            "controls": {
                "stale": {"description": "Result remains v0", "claims": list(k[2:] for k in rules)},
                "lost": {
                    "description": "Server acknowledges and discards writes",
                    "claims": [c["id"] for c in claims if c["id"].endswith(".stored")],
                },
            },
            "extra": {
                "readiness": {
                    "schema": "testence/readiness/1",
                    "oracle_adapters": ["api"],
                    "checks": [{"id": "stand", "type": "http", "path": "/names", "status": 200}],
                    "scenarios": {s["id"]: ["stand"] for s in scenarios},
                }
            },
        },
    )
    (root / "test_screens.py").write_text(source, encoding="utf-8")
    return groups


def preparation(root, groups, report):
    plan = root / "plan.json"
    assert load_plan(plan).id == "screens" and prepare_plan(plan, root)["status"] == "ready"
    for index, (screen, group) in enumerate(groups.items()):
        results = report["preparation"][screen] = {}
        for mode in ("single", "batch") if index % 2 == 0 else ("batch", "single"):
            data = results[mode] = {"shared": [], "cases": {}}
            parts = [group["cases"]] if mode == "batch" else [[case] for case in group["cases"]]
            for i, part in enumerate(parts):
                name = f"{screen}-{mode}-{i}"
                path = root / (name + ".json")
                write(path, {**group, "cases": part})
                start = time.perf_counter()
                document = batch(plan, path, root)
                write(root / (name + "-report.json"), document)
                data["shared"].append(
                    {
                        **document["shared"],
                        "elapsed_ms": round((time.perf_counter() - start) * 1000, 1),
                    }
                )
                for row in document["cases"]:
                    data["cases"][row["case_id"]] = {
                        "status": row["status"],
                        "preparation_ms": row["preparation_ms"],
                    }
                assert document["shared"]["maps"] == 1
                assert all(
                    row["status"] == ("blocked" if screen == "orders" else "ready_to_author")
                    for row in document["cases"]
                )
                if screen == "orders":
                    assert document["actions"][1]["matches"] == 2
                    assert all(
                        "within=(role='main')" in row["questions"][0] for row in document["cases"]
                    )
        if screen == "orders":
            # A separate, explicit author input. Preserve the ambiguous control above.
            scoped = copy.deepcopy(group)
            for case in scoped["cases"]:
                case["actions"][1]["within"] = {"role": "main"}
            path = root / "orders-scoped.json"
            write(path, scoped)
            document = batch(plan, path, root)
            write(root / "orders-scoped-report.json", document)
            assert document["shared"]["maps"] == 1
            assert document["actions"][1]["scope_probe"] == {"matches": 1, "visible": True}
            assert document["actions"][1]["matches"] == 1 and document["actions"][1]["usable"]
            assert len(document["cases"]) == 4 and document["status"] == "ready_to_author"
            assert all(row["status"] == "ready_to_author" for row in document["cases"])
            report["scoped_orders"] = document["shared"]
        write(root / "result.json", report)
        print(screen, flush=True)


def prove(root, report, phase):
    Stand.writes.clear()
    Stand.stale = phase == "stale"
    Stand.lose_writes = phase == "lost"
    negative = phase in ("stale", "lost")
    args = [
        sys.executable,
        "-m",
        "pytest",
        "test_screens.py",
        "--testence-headless",
        "--testence-browser-reuse",
        "-q",
    ]
    if negative:
        args += ["--testence-control", phase]
    runs = root / "runs"
    env = {
        **os.environ,
        "TESTENCE_DEBUG_PORT": "0",
        "PYTHONPATH": str(ROOT / "src"),
        "TESTENCE_RUNS_ROOT": str(runs),
        "TESTENCE_RUN_ID": "screen-" + phase,
    }
    start = time.perf_counter()
    with (root / f"{phase}.log").open("w") as log:
        proc = subprocess.run(
            args, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=600
        )
    folder = runs / ("screen-" + phase)
    run = LoadedRun.from_events(load_run(folder), folder)
    receipt = evaluate_ci(
        run_dir=folder, run_id=run.run_id, test_exit=proc.returncode, ui_plan=root / "plan.json"
    )
    write(root / f"{phase}-ci.json", receipt)
    report["runs"][phase] = {
        "id": run.run_id,
        "pytest": proc.returncode,
        "seconds": round(time.perf_counter() - start, 2),
    }
    write(root / "result.json", report)
    assert proc.returncode == int(negative), f"pytest exit {proc.returncode}, see {phase}.log"
    assert len(run.tests) == 24 and not run.integrity_errors, run.integrity_errors
    assert {t.case_id for t in run.tests} == report["cases"].keys()
    for t in run.tests:
        row = report["cases"][t.case_id]
        row["proof"][phase] = {
            "status": t.assurance,
            "execution": t.status,
            "ms": t.duration_ms,
            "native": sum(
                e["kind"] == "native.used" and e.get("proof_id") == t.proof_id for e in run.events
            ),
            "run": folder.relative_to(root).as_posix(),
            "pack": Path(t.pack_dir).as_posix() if t.pack_dir else None,
        }
    write(root / "result.json", report)
    for t in run.tests:
        affected = phase == "stale" or (phase == "lost" and t.case_id.startswith("notes"))
        assert t.assurance == ("violated" if affected else "verified") and not t.reruns, t.case_id
    if negative:
        assert receipt["quality"]["exit_code"] == 10
        failed = {
            e["assertion_id"]
            for e in run.events
            if e["kind"] == "assertion" and e["outcome"] == "failed"
        }
        if phase == "stale":
            assert failed == {f"a.{t.case_id}.ui" for t in run.tests}
        else:
            assert failed == {f"a.notes{i}.stored" for i in range(1, 5)}
            assert (
                sum(
                    e["kind"] == "assertion"
                    and e["oracle_kind"] == "ui"
                    and e["outcome"] == "passed"
                    for e in run.events
                )
                == 24
            )
    else:
        assert receipt["final_exit"] == 0, receipt["quality"]["errors"]
    assert sorted(Stand.writes) == [f"/api/notes/{key}" for key in SCREENS["notes"][2]]
    assert not Stand.saved
    print(report["runs"][phase], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    root = parser.parse_args().out.resolve()
    root.mkdir(exist_ok=False, parents=True)
    with LoopbackHTTPServer(("127.0.0.1", 0), Stand) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            groups = project(root, f"http://127.0.0.1:{server.server_port}")
            report = {
                "ok": False,
                "plan_digest": load_plan(root / "plan.json").digest,
                "first_proven_case_ms": None,
                "author_requested_remaps": None,
                "preparation": {},
                "runs": {},
                "cases": {
                    case["case_id"]: {
                        "authoring_ms": None,
                        "edits": None,
                        "tokens": None,
                        "tool_calls": None,
                        "proof": {},
                    }
                    for g in groups.values()
                    for case in g["cases"]
                },
            }
            preparation(root, groups, report)
            for phase in ("healthy", "stale", "lost", "restored"):
                prove(root, report, phase)
            runs = root / "runs"
            proof = evaluate_ci(
                run_dir=runs / "screen-restored",
                run_id="screen-restored",
                test_exit=report["runs"]["restored"]["pytest"],
                ui_plan=root / "plan.json",
                quality_mode="proven",
                negative_runs=[runs / "screen-stale", runs / "screen-lost"],
            )
            write(root / "proven.json", proof)
            assert proof["final_exit"] == 0, proof["quality"]["errors"]
            report["proven_claims"] = len(proof["quality"]["negative_proof"]["claims"])
            assert report["proven_claims"] == 28
            report["ok"] = True
            write(root / "result.json", report)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
