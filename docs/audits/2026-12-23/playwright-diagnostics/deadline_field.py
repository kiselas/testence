"""Cross-check manager wait margins with the independent presence experiment."""

import sys
from pathlib import Path

from bundle_compare import load
from module_replay import TRIALS
from presence_compare import DEFECTS, audit

from testence import timing
from testence.evidence import read_serial_ledger
from testence.timing_aggregate import load_aggregate


def verify(suite, output):
    if not __debug__:
        raise RuntimeError("Enable assertions for the independent check")
    sys.path.append(str(suite))
    audit(suite, output)
    legacy = suite / "runs" / "s8296-a-plain"
    assert "deadlines" not in timing.load(legacy)["wait_outcomes"]
    assert "deadlines" not in load_aggregate(legacy)["wait_outcomes"]
    for trial in TRIALS:
        name = output.name + "-" + trial
        folder = output / name
        run = suite / "runs" / name
        doc = timing.load(run)
        (test,) = doc["by_test"]
        result = doc["wait_outcomes"]
        assert result == test["wait_outcomes"] == load_aggregate(run)["wait_outcomes"]
        row = result["deadlines"]["expect_visible"]
        assert row["unmeasured"] == 0 and row["measured"] == 6 - int(trial in DEFECTS)
        (event,) = [e for e in read_serial_ledger(run) if e["kind"] == "test.waits"]
        top = [r for r in event["top"] if r["op"] == "expect_visible" and r["ms"] > 5000]
        assert len(top) == 2
        ok = [r for r in top if r["ok"]]
        assert len(ok) == 2 - int(trial in DEFECTS)
        assert all("confirmation" not in r for r in top if not r["ok"])
        confirmed = []
        for r in ok:
            budget, left = r["confirmation"]
            assert budget == 10000
            elapsed = budget - left / 1000
            assert elapsed <= r["ms"] + 0.051
            confirmed.append(elapsed)
        assert row["timeout_ms"] == 10000 and abs(row["confirmation_ms"] - max(confirmed)) < 0.001
        assert row["near"] == sum(ms >= 9000 for ms in confirmed)
        if trial != "plain":
            calls = load(folder / "presence.json")["calls"]
            engine = sorted(duration / 1e6 for _, duration, _ in calls[: len(ok)])
            gaps = [outer - inner for inner, outer in zip(sorted(confirmed), engine, strict=True)]
            assert all(gap >= -0.001 for gap in gaps)
            print(trial, "probe wrapper minus confirmation ms", [round(t, 3) for t in gaps])
        if row["near"]:
            assert "expect_visible" in timing.render(doc)
        print(trial, row)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
