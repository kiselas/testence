"""Substitute equal HTTP records after genuine clicks, leaving the plan and test intact."""

import json
import os
import subprocess
import sys
from pathlib import Path

from series85 import ARMS, series83

FIXTURE = """
from copy import copy


@pytest.fixture(autouse=True)
def swapped_reply(ex, variant, monkeypatch):
    def replace(record):
        assert record.method == "POST" and record.url.endswith("/api/save/" + variant)
        assert record.status == 201 and record.response_body and not record.mocked
        index, = [i for i, row in enumerate(ex.engine._net) if row is record]
        clone = copy(record)
        assert clone == record and clone is not record
        ex.engine._net[index] = clone
        Path("swap-" + variant).write_text(str(index))
        return clone

    if variant == "reference":
        verify = ex.verify_state

        def substituted(*args, **kwargs):
            record, = [row for row in ex.engine._net if row.method == "POST"]
            # The UI may update while the original response body is still being
            # delivered. Observe its completion before injecting a completed copy.
            assert ex.engine.wait_for_response(
                "/api/save/reference", method="POST", predicate=lambda row: row is record,
                timeout_ms=3000,
            ) is record
            replace(record)
            return verify(*args, **kwargs)

        monkeypatch.setattr(ex, "verify_state", substituted)
    if variant == "helper":
        wait = ex.engine.wait_for_response

        def completed(*args, **kwargs):
            return replace(wait(*args, **kwargs))

        monkeypatch.setattr(ex.engine, "wait_for_response", completed)
"""


def child(out, project, changed):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence
    from testence.metrics import read_raw_run

    assert Path(testence.__file__).resolve().parent.parent == project / "src"
    bench.FORM_OBSERVER += FIXTURE

    class Counted(bench.Handler):
        def do_POST(self):
            super().do_POST()
            Counted.server_state = self.server

    try:
        bench.run(out, bench.VALID, handler=Counted, channel=series83.CHANNEL, check_integrity=True)
    except AssertionError as error:
        assert changed and error.args == (out / "pytest.log",)
    state = Counted.server_state
    assert state.forms == state.writes == dict.fromkeys(bench.VALID, 1)
    assert (out / "result.json").exists() is not changed
    ci = json.loads((out / "ci.json").read_bytes())
    assert ci["test"]["exit_code"] == int(changed)
    assert ci["quality"]["exit_code"] == (10 if changed else 0)
    run = out / "runs" / ("fresh-" + out.name)
    events = read_raw_run(run)
    data = bench.scale.LoadedRun.from_events(events, run)
    assert not data.integrity_errors and len(data.tests) == 4
    bench.scale.verify_form_checks(data, 4)
    for name in bench.VALID:
        (verdict,) = [t.assurance for t in data.tests if t.nodeid.endswith("[" + name + "]")]
        fault = name in ("reference", "helper")
        assert (out / ("swap-" + name)).exists() == fault
        rows = [e for e in events if e.get("test", "").endswith("[" + name + "]")]
        (end,) = [e for e in rows if e["kind"] == "test.end"]
        (click,) = [
            e
            for e in rows
            if e["kind"] == "step.end" and e.get("operation", {}).get("method") == "click"
        ]
        assert click["status"] == "ok" and click["step"] == "s2"
        writes = [e for e in rows if e["kind"] == "persistence.write"]
        (stored,) = [
            e for e in rows if e.get("assertion_id") == "a.stored" and e["kind"] == "assertion"
        ]
        visible = [
            e for e in rows if e.get("assertion_id") == "a.visible" and e["kind"] == "assertion"
        ]
        if changed and fault:
            assert not writes and verdict != "verified"
            assert "original browser mutation" in stored["persistence"]["error"]
            if name == "helper":
                assert stored["outcome"] == "inconclusive" and not visible and not state.reads[name]
            else:
                assert stored["outcome"] == "passed" and state.reads[name] == 1
        else:
            assert len(writes) == 1 and verdict == "verified"
        if not (changed and name == "helper"):
            assert [e["outcome"] for e in visible] == ["passed"]
        print(
            name,
            end["status"],
            verdict,
            stored["event_id"],
            len(writes),
            state.reads[name],
            stored["persistence"].get("error"),
        )


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) > 2:
        child(root, Path(sys.argv[2]), sys.argv[3] == "check")
    else:
        directory = root / "copies"
        directory.mkdir()
        for arm in ARMS:
            project = root / arm
            path = directory / arm
            with path.with_suffix(".log").open("x") as log:
                subprocess.run(
                    [sys.executable, "-B", __file__, str(path), str(project), arm],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
            print(arm, *path.with_suffix(".log").read_text().splitlines()[-4:], sep="\n")
        for file in ("test_save.py", "plan.json", "conftest.py", "forms.json"):
            assert (directory / "base" / file).read_bytes() == (
                directory / "check" / file
            ).read_bytes()
