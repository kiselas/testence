"""A successful read cannot fill a hole in the reviewed click's capture."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "bench"))
import persistence_proof as proof  # noqa: E402


def measure(path):
    # Reuse the stock plan, action sequence, check IDs and four-worker runner.
    # Limit only the double submission. Both POSTs still reach the fixture.
    click = "        ex.click(save)"
    setup = """        if variant=="twice":
            from testence.engine import playwright_cdp
            monkeypatch.setattr(playwright_cdp,"_TAP_RECORD_CAP",ex.engine.net_mark()+1)
"""
    assert proof.TEST.count(click) == 1
    test = proof.TEST.replace("def test_save(ex,", "def test_save(monkeypatch,ex,").replace(
        click, setup + click
    )
    test += """
    if variant=="twice":
        assert ex.engine.network_limit_hits()==1
"""
    compile(test, "test_save.py", "exec")
    cases = ["reference", "twice", "shortcut", "helper"]
    data = proof.run(path, cases, test=test)
    assert data["pytest"] == 0 and data["quality"] == 10
    assert data["results"] == {k: proof.OUTCOMES[k] for k in cases}
    assert data["writes"]["twice"] == 2 and data["reads"]["twice"] == 1
    events = [
        e
        for e in proof.load_run(path / "runs" / data["id"])
        if str(e.get("test", "")).endswith("[twice]")
    ]
    assert not any(e["kind"] == "persistence.write" for e in events)
    checks = [e for e in events if e["kind"] == "assertion"]
    assert [(e["assertion_id"], e["oracle_kind"], e["outcome"]) for e in checks] == [
        ("a.visible", "ui", "passed"),
        ("a.stored", "api", "passed"),
    ]
    assert "incomplete network capture" in checks[1]["persistence"]["error"]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    measure(Path(sys.argv[1]).resolve())
