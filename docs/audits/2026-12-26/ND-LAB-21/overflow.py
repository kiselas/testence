"""Reproduce an omitted second browser POST with the old and current state oracle."""

import json
import sys
import threading
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

from testence import oracle
from testence.api import ApiClient
from testence.dsl import Actions
from testence.engine import Target, playwright_cdp
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore
from testence.loopback import LoopbackHTTPServer

PAGE = b"""<!doctype html><form><label>Unit<input name="unit"></label>
<button>Save</button></form><p id="receipt">Pending</p>
<script>
window.audit = [];
const form = document.querySelector("form");
for (const type of ["input", "click", "submit"])
    form.addEventListener(type, e => audit.push([e.type,e.isTrusted]));
form.onsubmit = async e => {
    e.preventDefault();
    const body = JSON.stringify(Object.fromEntries(new FormData(form)));
    const replies = await Promise.all(Array.from({length: COUNT}, async () => {
        const response = await fetch('/api/' + location.pathname.split('/').pop(),
            {method:'POST', headers:{'Content-Type':'application/json'}, body});
        if (!response.ok) throw Error("failed write");
        return response.json();
    }));
    if (replies.every(row => row.unit === replies[0].unit))
        document.querySelector('#receipt').textContent = 'Saved ' + replies[0].unit;
};
</script>"""


@contextmanager
def site():
    cases = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, data, kind="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            _, route, case = self.path.partition("/edit/")
            if route:
                return self.respond(cases[case]["html"], "text/html")
            if self.path.startswith("/api/"):
                row = cases[self.path[5:]]
                row["reads"].append(self.headers.get("Cache-Control"))
                return self.respond(json.dumps(row["stored"]).encode())
            self.send_error(404)

        def do_POST(self):  # noqa: N802
            assert self.path.startswith("/api/")
            row = cases[self.path[5:]]
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            with row["lock"]:
                row["posts"].append(raw)
                row["stored"] = json.loads(raw)
            # Even the first response cannot complete before both writes reach the app.
            row["barrier"].wait(timeout=5)
            self.respond(raw)

    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            yield cases, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def run(engine, writer, store, cases, url, mod, mode):
    case = f"{mod.__name__}-{mode}"
    count = 2 if mode in ("double", "overflow") else 1
    limited = mode == "overflow"
    expected = {"unit": "box-" + case}
    row = cases[case] = dict(
        html=PAGE.replace(b"COUNT", str(count).encode()),
        reads=[],
        posts=[],
        stored={"unit": "old"},
        barrier=threading.Barrier(count),
        lock=threading.Lock(),
    )
    path = "/api/" + case
    actions = Actions(engine, writer, case, store)
    actions.goto(url + "/edit/" + case)
    actions.fill(Target("label", "Unit"), expected["unit"])
    before = engine.network_limit_hits()
    mark = engine.net_mark()
    assert before == int(mode == "after")
    limit = patch.object(playwright_cdp, "_TAP_RECORD_CAP", mark + 1) if limited else nullcontext()
    with ApiClient(url) as api, limit:
        try:
            result = mod.save_and_verify_state(
                actions,
                Target("role", "button", name="Save"),
                name="unit",
                request=mod.RequestExpectation(path, "POST", origin=url),
                read=lambda: api.get_fresh(path),
                expected=mod.ExpectedState.fields("saved unit", expected),
                deadline_ms=0,
                claim_id="unit",
                assertion_id="persisted",
            )
        except mod.OracleFailed:
            outcome = "failed"
        except mod.OracleInconclusive:
            outcome = "inconclusive"
        else:
            outcome = result.outcome
    actions.expect_text(
        Target("css", "#receipt"),
        "Saved " + expected["unit"],
        claim_id="unit",
        assertion_id="saved",
    )
    assert engine.native_page().evaluate("window.audit") == [
        ["input", True],
        ["click", True],
        ["submit", True],
    ]
    hits = engine.network_limit_hits() - before
    captured = engine.network_log()[mark:]
    wanted = (
        "failed"
        if mode == "double"
        else ("inconclusive" if limited and mod is oracle else "passed")
    )
    print(
        case,
        "POST",
        len(row["posts"]),
        "captured",
        len(captured),
        "prior",
        before,
        "hits",
        hits,
        "GET",
        len(row["reads"]),
        outcome,
        flush=True,
    )
    assert len(row["posts"]) == count and len(set(row["posts"])) == 1
    assert row["stored"] == expected
    assert hits == int(limited) and len(captured) == count - hits
    assert all(
        r.method == "POST"
        and r.url == url + path
        and r.status == 200
        and not r.mocked
        and r.json_body() == expected
        for r in captured
    )
    assert outcome == wanted, case
    assert row["reads"] == ["no-cache"] * int(wanted == "passed")
    return case, wanted, len(captured)


def verify(path, results):
    with (path / "overflow/run.jsonl").open(encoding="utf-8") as file:
        groups = groupby((json.loads(line) for line in file), key=lambda e: e["test"])
        for (case, outcome, count), (key, group) in zip(results, groups, strict=True):
            assert key == case
            events = list(group)
            steps = [e for e in events if e["kind"] == "step.end"]
            assert [(e["step"], e["status"]) for e in steps] == [
                (f"s{i}", "ok") for i in range(1, 5)
            ]
            assert [e["operation"]["method"] for e in steps[1:]] == ["fill", "click", "expect_text"]
            assert all(
                e["operation"]["dispatch"] == "returned" and not e.get("weakenings")
                for e in steps[1:]
            )
            assert [
                (e["claim_id"], e["assertion_id"], e["oracle_kind"], e["outcome"], e.get("step"))
                for e in events
                if e["kind"] == "assertion"
            ] == [
                ("unit", "persisted", "api", outcome, None),
                ("unit", "saved", "ui", "passed", "s4"),
            ]
            [proof] = [e for e in events if e["kind"] == "oracle"]
            assert proof["observation"]["outcome"] == outcome
            assert proof["observation"]["attempts"] == int(outcome == "passed")
            assert proof["operation"]["matching_requests"] == count


def main(baseline, path):
    path.mkdir(exist_ok=False)
    engine = playwright_cdp.PlaywrightCdpEngine(
        headed=False, debug_port=0, capture_network_bodies=True
    )
    store = FingerprintStore(path / "memory.json", worker="")
    results = []
    with (
        site() as (cases, url),
        EvidenceWriter(path, run_id="overflow", worker="", project_id="synthetic") as writer,
    ):
        try:
            engine.start()
            for mod in (baseline, oracle):
                engine.reset_taps()
                for mode in ("single", "double", "overflow", "after"):
                    results.append(run(engine, writer, store, cases, url, mod, mode))
        finally:
            engine.stop()
    assert len(results) == 8
    verify(path, results)
    print("verified", len(results), "scenarios")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    import baseline

    main(baseline, Path(sys.argv[2]).resolve())
