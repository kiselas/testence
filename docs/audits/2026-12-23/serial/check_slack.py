"""Run offline rejection controls against a local, synthetic NextDish ledger."""

import sys
from pathlib import Path

import pytest
from analyze import analyze, login_slack

from testence.metrics import load_run


def check(suite, number):
    baseline = analyze(suite, number)["move_from_second_window"]
    events = load_run(suite / "runs" / f"nd058-{number}")
    bounds = list(
        zip(
            (e for e in events if e["kind"] == "test.start"),
            (e for e in events if e["kind"] == "test.end"),
            strict=True,
        )
    )
    net = next(
        e
        for e in events
        if e["kind"] == "net"
        and e["case_id"] == "banquets.ru.core-454"
        and any(m["path"] == "/api/auth/login" for m in e["mutations"])
    )
    setup = next(
        e
        for e in events
        if e["kind"] == "test.phase"
        and e["case_id"] == "table-service.ru.core-339"
        and e["phase"] == "setup"
    )
    for replacement in [
        [],
        [net, net],
        [dict(net, attempt_id="other")],
        [dict(net, mutations=[dict(m, status=429) for m in net["mutations"]])],
    ]:
        with pytest.raises(ValueError, match="login"):
            login_slack([e for e in events if e is not net] + replacement, bounds)
    with pytest.raises(ValueError, match="boundary"):
        login_slack([e for e in events if e is not setup], bounds)
    with pytest.raises(ValueError, match="impossible move"):
        login_slack(events, bounds, move_ms=baseline["work_ms"] + 1)
    for extra in (-1, 0, 1):
        moved = baseline["net_saving_ceiling_ms"] + extra
        result = login_slack(events, bounds, move_ms=moved)
        assert result["replacement_wait_floor_ms"] == max(extra, 0)
        assert result["net_saving_ceiling_ms"] + result["replacement_wait_floor_ms"] == moved
    print(number, "6 invalid inputs rejected, 3 timing boundaries checked")


if __name__ == "__main__":
    for run in (463, 470):
        check(Path(sys.argv[1]), run)
