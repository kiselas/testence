"""Show whether a test client can repair the state between UI confirmation and readback."""

import sys
import threading
from collections import Counter
from pathlib import Path

from testence.assurance import evaluate_attempt
from testence.contracts import load_plan
from testence.debug import debug
from testence.export import LoadedRun
from testence.loopback import LoopbackHTTPServer
from testence.metrics import load_run
from testence.ui_policy import ui_plan_errors

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "bench"))
from persistence_proof import PLAN, TEST, Handler, write  # noqa: E402


class DelayedWrite(Handler):
    def do_GET(self):  # noqa: N802
        if self.path == "/api/state/repaired":
            with self.server.lock:
                self.server.reads["repaired"] += 1
                count = self.server.writes["repaired"]
            self.send('{"stored":true}' if count >= 2 else '{"stored":false}')
            return
        return super().do_GET()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    key = "    attempts=0"
    assert TEST.count(key) == 1
    test = TEST.replace(
        key,
        """    if variant=="repaired":
        assert testence_api.get_fresh(state).json["stored"] is False
        assert testence_api.post("/api/save/"+variant).status==201
    attempts=0""",
    )
    out = Path(sys.argv[1]).resolve()
    out.mkdir(exist_ok=False)
    write(out / "plan.json", PLAN)
    (out / "test_save.py").write_text(
        test.replace("VARIANTS", repr(["reference", "repaired"])), encoding="utf-8"
    )
    (out / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    with LoopbackHTTPServer(("127.0.0.1", 0), DelayedWrite) as server:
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
            result = debug(out, "test_save.py", allow_multiple=True)
        finally:
            server.shutdown()
            thread.join()
    print(
        "run", result["run_id"], result["exit_code"], result["workers"], server.writes, server.reads
    )
    assert result["exit_code"] == 0 and result["workers"] == 1, result["output_tail"]
    assert server.writes == server.reads == {"reference": 1, "repaired": 2}
    path = Path(result["run_dir"])
    events = load_run(path)
    run = LoadedRun.from_events(events, path)
    assert not run.integrity_errors and len(run.tests) == 2
    for variant in ["reference", "repaired"]:
        rows = [e for e in events if str(e.get("test", "")).endswith("[" + variant + "]")]
        end = next(e for e in rows if e["kind"] == "test.end")
        assert end["status"] == "passed"
        verdict = evaluate_attempt(rows, end)["assurance"]
        assert verdict == end["assurance"]
        if variant == "reference":
            assert verdict == "verified"
        print(
            variant,
            verdict,
            [
                (e["seq"], e["kind"], e.get("method"), e.get("assertion_id"))
                for e in rows
                if e["kind"] in {"api.request", "persistence.write", "assertion"}
            ],
        )
    print("review", ui_plan_errors(run, load_plan(out / "plan.json")))
