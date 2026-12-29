"""Report browser GET groups without leaking paths or mixing them with the API client."""

import json

import pytest

from testence import timing
from testence.cli import main
from testence.engine import NetRecord
from testence.evidence import EvidenceWriter
from testence.oracle_suggest import net_digest
from testence.timing_aggregate import aggregate, load_aggregate
from testence.timing_browser import BrowserReads, browser_row
from tests.test_timing_aggregate import parallel

PRIVATE = "opaque-browser-path"


def run(root, name, reads):
    with EvidenceWriter(root, run_id=name, worker="") as writer:
        writer.emit("run.start")
        for test in ("one", "two"):
            writer.emit("test.start", test=test)
            writer.emit("api.request", test=test, method="GET", duration_ms=2, url="/api/client")
            if reads is not None:
                writer.emit("net", test=test, reads=reads, mutations=[], bodies=False)
            writer.emit("test.phase", test=test, phase="call", duration_ms=10)
            writer.emit("test.end", test=test, status="passed", duration_ms=11)
        writer.emit("run.end", duration_ms=30, run_status="passed")
    return writer.run_dir


def test_browser_groups_do_not_claim_same_url_or_status(tmp_path, capsys):
    digest = net_digest(
        [
            NetRecord(method, f"http://private.test/api/{PRIVATE}?q={i}", status, 0, 1)
            for i, (method, status) in enumerate(
                [("GET", 404), ("GET", 200), ("HEAD", 200), ("OPTIONS", 204)]
            )
        ],
        bodies=False,
    )
    assert digest
    a = run(tmp_path, "a", digest["reads"])
    b = run(tmp_path, "b", None)
    expected = dict(
        digests=2, invalid=0, at_limit=0, gets=4, groups=2, repeated_groups=2, additional_gets=2
    )
    raw = timing.load(a)
    agg = load_aggregate(a)
    assert (
        raw["browser_reads"]
        == agg["browser_reads"]
        == agg["workers"][0]["browser_reads"]
        == expected
    )
    assert raw["api"]["calls"] == raw["polling"]["api_calls"] == 2
    assert [r["browser_reads"]["additional_gets"] for r in raw["by_test"]] == [1, 1]
    assert PRIVATE not in json.dumps(agg)
    assert main(["timing", str(a), str(b), "--json"]) == 0
    data = capsys.readouterr().out
    assert PRIVATE not in data
    report = json.loads(data)
    assert (
        report["before"]["browser_reads"] == expected and report["after"]["browser_reads"] is None
    )
    assert (
        "4 recorded GETs, 2 additional within 2 repeated path groups -> no digest"
        in timing.render(report)
    )
    assert "browser   4 recorded GETs" in timing.render(raw)


def test_no_observation_differs_from_zero_and_limit(tmp_path):
    assert timing.load(run(tmp_path, "a", None))["browser_reads"] is None
    zero = timing.load(run(tmp_path, "b", []))
    assert zero["browser_reads"]["gets"] == 0 and zero["browser_reads"]["digests"] == 2
    rows = [dict(method="GET", path=f"/{PRIVATE}/{i}", n=1) for i in range(30)]
    limited = timing.load(run(tmp_path, "c", rows))
    assert limited["browser_reads"]["at_limit"] == 2
    assert "2 at group limit" in timing.render(limited)


@pytest.mark.parametrize("bad", [None, 0, True, -1, 1.5, 10**15, "4", {}])
def test_bad_count_suppresses_totals(tmp_path, bad):
    path = run(tmp_path, "a", [dict(method="GET", path="/private", n=bad)])
    report = timing.load(path)
    assert report["browser_reads"] == load_aggregate(path)["browser_reads"]
    assert report["browser_reads"]["invalid"] == 2
    assert report["browser_reads"]["additional_gets"] is None
    assert "unknown (incomplete run or invalid digest)" in timing.render(report)


def test_bad_digest_or_incomplete_ledger_cannot_give_zero_or_partial_counts():
    item = dict(method="GET", path="/private", n=2)
    for malformed in (
        None,
        {},
        [None],
        [item, item],
        [item] * 31,
        [dict(item, method=[])],
        [dict(item, path="")],
    ):
        data = BrowserReads()
        data.observe({"reads": [item]})
        assert browser_row([data], complete=False)["gets"] is None
        data.observe({"reads": malformed})
        result = browser_row([data], complete=True)
        assert result["invalid"] == 1 and result["gets"] is None


def test_thousand_attempts_group_only_within_each_worker_digest():
    events = parallel()
    for e in events:
        if e["kind"] == "test.waits":
            e.update(kind="net", reads=[dict(method="GET", path=PRIVATE, n=3)])
    report = aggregate(events)
    assert PRIVATE not in json.dumps(report)
    assert report["browser_reads"]["additional_gets"] == 2000
    assert report["browser_reads"]["groups"] == 1000
    assert [worker["browser_reads"]["gets"] for worker in report["workers"]] == [750] * 4
    assert aggregate(events[:-1])["browser_reads"]["gets"] is None
