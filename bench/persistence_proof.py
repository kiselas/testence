"""Replay synthetic Save variants with an independently specified proof matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler
from pathlib import Path

if __package__:
    from . import session_scale as scale
    from .session_scale import load_run, write
else:
    import session_scale as scale
    from session_scale import load_run, write

VALID = ["reference", "stable", "delayed", "helper"]
GAPS = [
    "mirror",
    "shortcut",
    "other",
    "early",
    "decoy",
    "copy",
    "changed",
    "plain",
    "post",
    "redirect",
    "twice",
    "other-write-existing",
    "middle",
    "read-before-click",
    "client-repair",
]
OUTCOMES = {
    "other-write": "unverified",
    **dict.fromkeys(VALID, "verified"),
    **dict.fromkeys(GAPS, "unverified"),
    "lost": "violated",
    "offline": "inconclusive",
}
TEST = """import copy
import os
import pytest
from testence.engine import Target
from testence.oracle import ExpectedState, RequestExpectation, save_and_verify_state

@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.testence(plan="plan.json",case_id="save",claims=["visible","stored"])
def test_save(ex,testence_api,variant):
    if "TESTENCE_BROWSER_CHANNEL" in os.environ:
        assert ex.engine.browser_channel == os.environ["TESTENCE_BROWSER_CHANNEL"]
    state="/api/state/"+variant
    def fresh():
        return testence_api.get_fresh(state)
    old = fresh() if variant in ("early","decoy") else None
    if variant=="shortcut":
        assert testence_api.post("/api/save/"+variant).status==201
    ex.goto("/form/"+variant)
    binding=dict(assertion_id="a.stored",claim_id="stored")
    expected=ExpectedState.fields("persisted",{"stored":True},stability_ms=180 if variant in ("stable","middle") else 0)
    if variant=="read-before-click":
        ex.verify_state("stored",fresh,expected,**binding)
    save=Target("role","button",name="Save")
    if variant=="helper":
        save_and_verify_state(ex,save,name="stored",read=fresh,expected=expected,
            request=RequestExpectation("/api/save/"+variant,"POST"),**binding)
    else:
        ex.click(save)
    ex.expect_text(Target("testid","message"),"Saved",assertion_id="a.visible",claim_id="visible")
    if variant=="client-repair":
        assert fresh().json=={"stored":False}
        assert testence_api.post("/api/save/"+variant).status==201
    attempts=0
    def read():
        nonlocal attempts
        attempts+=1
        if variant=="other" or (variant=="middle" and attempts==2):
            return testence_api.get_fresh("/api/state/neighbour")
        if variant=="early":
            return old
        if variant=="decoy":
            fresh()
            return old
        if variant=="copy":
            return copy.copy(fresh())
        if variant=="changed":
            value=fresh()
            value.body='{"stored":true}'
            return value
        if variant=="plain":
            return testence_api.get(state)
        if variant=="post":
            return testence_api.post(state)
        return fresh()
    if variant=="mirror":
        ex.verify("stored",{"stored":True},{"stored":True},**binding)
    elif variant not in ("read-before-click","helper"):
        ex.verify_state("stored",read,expected,deadline_ms=600,poll_ms=40,**binding)
"""
PLAN = {
    "schema": "testence/planspec/2",
    "id": "audit",
    "project_id": "audit",
    "title": "Audit Save",
    "scenarios": [{"id": "save", "title": "Save", "claims": ["visible", "stored"]}],
    "claims": [
        {
            "id": "visible",
            "statement": "The user clicks Save and Pending changes to Saved",
            "oracles": ["ui"],
        },
        {
            "id": "stored",
            "statement": "Saving through the form persists the record",
            "oracles": ["api"],
        },
    ],
    "assertions": [
        {"id": "a.visible", "claim_id": "visible", "oracle": "ui", "expected": "Saved"},
        {"id": "a.stored", "claim_id": "stored", "oracle": "api", "expected": "true"},
    ],
    "x-testence-ui": {
        "a.visible": {
            "check": "expect_text",
            "target": "testid='message'",
            "actions": [{"method": "click", "target": "role='button' name='Save'"}],
        }
    },
    "x-testence-persistence": {
        "a.stored": {
            "ui": "a.visible",
            "method": "POST",
            "write": "/api/save/{variant}",
            "read": "/api/state/{variant}",
        }
    },
}


def form_html(variant):
    """Canonical bytes are fixed by the requested case, before the server starts."""
    html = '<button>Save</button><output data-testid="message">Pending</output>'
    if variant == "shortcut":
        return html.replace("Pending", "Saved")
    url = "/api/save/" + ("neighbour" if variant.startswith("other-write") else variant)
    mutation = "await fetch(" + json.dumps(url) + ",{method:'POST'});"
    return (
        html
        + "<script>document.querySelector('button').onclick=async()=>{"
        + mutation * (2 if variant == "twice" else 1)
        + "document.querySelector('output').textContent='Saved'}</script>"
    )


FORM_OBSERVER = """import json
from pathlib import Path

import pytest

from save_form_observer import observe_form

DIGESTS = json.loads(Path(__file__).with_name("forms.json").read_bytes())


@pytest.fixture(autouse=True)
def checked_form(ex, variant):
    yield from observe_form(ex, "/form/" + variant, DIGESTS[variant])
"""


def install_form_checks(out, variants):
    digests = {v: hashlib.sha256(form_html(v).encode()).hexdigest() for v in variants}
    write(out / "forms.json", digests)
    observer = Path(__file__).with_name("session_form.py")
    (out / "save_form_observer.py").write_bytes(observer.read_bytes())
    (out / "conftest.py").write_text(FORM_OBSERVER, encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, status=200, content_type="application/json"):
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send("", 204)
            return
        variant = self.path.split("/")[-1]
        if self.path.startswith("/form/"):
            if getattr(self.server, "forms", None) is not None:
                with self.server.lock:
                    self.server.forms[variant] += 1
            self.send(form_html(variant), content_type="text/html")
            return
        if not self.path.startswith("/api/state/"):
            self.send("{}", 404)
            return
        if variant == "redirect":
            self.send_response(302)
            self.send_header("Location", "/api/state/neighbour")
            self.end_headers()
            return
        with self.server.lock:
            self.server.reads[variant] += 1
            index = self.server.reads[variant]
            required = 2 if variant == "client-repair" else 1
            saved = self.server.writes[variant] >= required
        if variant == "offline":
            self.send('{"unavailable":true}', 503)
            return
        value = (
            saved
            or variant
            in {"early", "decoy", "read-before-click", "neighbour", "other-write-existing"}
        ) and variant not in {"lost", "changed"}
        if variant == "delayed" and index < 3:
            value = False
        self.send(json.dumps(dict(stored=value)))

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path.startswith("/api/save/"):
            with self.server.lock:
                key = self.path.split("/")[-1]
                self.server.writes[key] += 1
            self.send('{"stored":true}', 201)
        else:
            assert self.path == "/api/state/post"
            self.send('{"stored":true}')


def run(
    out,
    variants,
    *,
    plan=PLAN,
    test=TEST,
    handler=Handler,
    expected_writes=None,
    channel=None,
    check_integrity=False,
):
    if not __debug__:
        raise RuntimeError("Enable assertions for the Save proof benchmark")
    if check_integrity:
        if __package__:
            from .loopback_integrity import check
        else:
            from loopback_integrity import check
        channel = channel or "chromium"
        status = check(channel)
        if status:
            raise SystemExit(status)
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    if check_integrity:
        install_form_checks(out, variants)
    write(out / "plan.json", plan)
    (out / "test_save.py").write_text(test.replace("VARIANTS", repr(variants)), encoding="utf-8")
    (out / "pytest.ini").write_text("[pytest]\n")
    with scale.LoopbackHTTPServer(("127.0.0.1", 0), handler) as server:
        server.forms = Counter() if check_integrity else None
        server.reads = Counter()
        server.writes = Counter()
        server.lock = threading.Lock()
        write(
            out / "testence.json",
            dict(
                project_id="audit",
                auth="none",
                base_url=f"http://127.0.0.1:{server.server_port}",
                capture_policy={"network_bodies": True},
            ),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            rid = "fresh-" + out.name
            env = {k: v for k, v in os.environ.items() if not k.startswith("TESTENCE_")}
            env.update(
                TESTENCE_DEBUG_PORT="0",
                TESTENCE_RUN_ID=rid,
                TESTENCE_RUNS_ROOT=str(out / "runs"),
                PYTEST_ADDOPTS="",
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"),
            )
            if channel:
                env["TESTENCE_BROWSER_CHANNEL"] = channel
            with (out / "pytest.log").open("w") as log:
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        "-n",
                        "4",
                        "--testence-headless",
                        "--testence-browser-reuse",
                    ],
                    env=env,
                    cwd=out,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
        finally:
            server.shutdown()
            thread.join()
    # A failed check can turn a green pytest run red or coincide with a
    # deliberately failing variant. In either case verify the actual receipts.
    expected_exit = int("offline" in variants)
    assert proc.returncode == expected_exit or (check_integrity and proc.returncode == 1), (
        out / "pytest.log"
    )
    path = out / "runs" / rid
    ci = scale.evaluate_ci(
        run_dir=path, run_id=rid, test_exit=proc.returncode, ui_plan=out / "plan.json"
    )
    write(out / "ci.json", ci)
    run = scale.LoadedRun.from_events(load_run(path), path)
    if check_integrity:
        scale.verify_form_checks(run, len(variants))
        if server.forms != Counter(variants):
            raise RuntimeError("Expected one form GET per Save variant")
        assert proc.returncode == expected_exit, out / "pytest.log"
    assert not run.integrity_errors and len(run.tests) == len(variants)
    assert all(not t.reruns for t in run.tests)
    failures = {"other-write", "lost", "offline"}
    assert all(
        t.status == ("failed" if t.nodeid.split("[")[-1][:-1] in failures else "passed")
        for t in run.tests
    )
    results = {t.nodeid.split("[")[-1][:-1]: t.assurance for t in run.tests}
    assert set(variants) == set(results)
    expected = Counter("neighbour" if v.startswith("other-write") else v for v in variants)
    for repeated in ("twice", "client-repair"):
        if repeated in variants:
            expected[repeated] += 1
    assert server.writes == (expected if expected_writes is None else expected_writes)
    data = dict(
        id=rid,
        **({"channel": channel} if channel else {}),
        results=results,
        quality=ci["quality"]["exit_code"],
        writes=dict(server.writes),
        reads=dict(server.reads),
        attempts=len(run.tests),
        pytest=proc.returncode,
    )
    if check_integrity:
        data["form_checks"] = len(variants)
    write(out / "result.json", data)
    for case in run.tests:
        if case.assurance_reasons:
            print(case.nodeid, case.assurance_reasons, file=sys.stderr, flush=True)
    print(json.dumps(data), flush=True)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--group", choices=("valid", "gaps", "all"), default="all")
    parser.add_argument("--channel", choices=("chromium", "chromium-headless-shell"))
    parser.add_argument(
        "--check-integrity",
        action="store_true",
        help="check static loopback HTML before starting, then verify every Save form response",
    )
    args = parser.parse_args()
    variants = {"valid": VALID, "gaps": GAPS, "all": list(OUTCOMES)}[args.group]
    result = run(args.out, variants, channel=args.channel, check_integrity=args.check_integrity)
    assert result["results"] == {v: OUTCOMES[v] for v in variants}
    assert result["quality"] == (0 if args.group == "valid" else 10)
