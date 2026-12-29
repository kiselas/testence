"""Cross-clock controls. All times in the arithmetic examples are in ns."""

import json
from hashlib import sha256
from types import SimpleNamespace
from typing import Any

import pytest
import save_report
import step_clock
from hidden_polls import PARTS, breakdown, command, load_polls
from native_waits import native_waits
from playwright.sync_api import sync_playwright


def row(key=4) -> dict[str, Any]:
    return dict(
        id=key,
        budget=100,
        strict=True,
        hidden=True,
        visible=False,
        omit=False,
        loops=1,
        late=0,
        ok=True,
        backoff=[20],
        cpuUs=6,
        elapsedNs=90,
        abortNs=None,
        polls=2,
        spans=[[5, 20, "retry"], [60, 85, "return"]],
        lookups=[[7, 15, "done", True], [63, 80, "done", True]],
    )


@pytest.mark.parametrize(
    ("lag", "gap", "lookup"),
    [
        ((-8, -2), (0, 0), (0, 0)),
        ((-3, 12), (0, 0), (0, 2)),
        ((45, 50), (5, 20), (17, 17)),
        ((100, 120), (40, 40), (25, 25)),
    ],
)
def test_intersections(lag, gap, lookup):
    r = row()
    costs = command(r, "ok", 100, 100)
    result = breakdown([[120, 100, "ok"]], [(r, costs)], dict(lag_min=lag[0], lag_max=lag[1]))
    assert [result[k] for k in PARTS] == [5, 25, 15, 40, 5, 10, 0]
    assert (result["timed_gap_after_min"], result["timed_gap_after_max"]) == gap
    assert (result["lookup_after_min"], result["lookup_after_max"]) == lookup
    assert result["node_cpu"] == 6000 and result["polls"] == 2


@pytest.mark.parametrize("cut", [None, [63, 73, "cut", True], [63, 69, "done", True]])
def test_cancellation_and_host_gap(cut):
    r = row()
    r.update(ok=False, abortNs=73)
    r["spans"][1] = [60, 73, "cut"]
    r["lookups"][1] = cut
    last = row(9)
    rows = [(r, command(r, "timeout", 100, 100)), (last, command(last, "ok", 100, 100))]
    metrics = breakdown(
        [[5, 100, "timeout"], [125, 100, "ok"]], rows, dict(lag_min=110, lag_max=110)
    )
    assert metrics["timed_gap_after_min"] == metrics["timed_gap_after_max"] == 40
    assert metrics["lookup_after_min"] == metrics["lookup_after_max"] == 25
    assert metrics["between_calls"] == 20 and metrics["cuts"] == 1
    assert sum(metrics[k] for k in PARTS) == 220


def test_timeout_between_polls_remains_tail():
    r = row()
    r.update(ok=False, abortNs=45, polls=1, spans=r["spans"][:1], lookups=r["lookups"][:1])
    c = command(r, "timeout", 100, 100)
    assert c["tail_ns"] == 70 and c["gap_ns"] == 0


def test_no_backoff_does_not_count_as_timer():
    r = row()
    r.update(backoff=[], budget=99)
    c = command(r, "ok", 100, 99)
    m = breakdown([[0, 100, "ok"]], [(r, c)], dict(lag_min=150, lag_max=150))
    assert m["gap"] == m["gap_without_timer"] == 40
    assert m["timed_gap_after_max"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        dict(strict=1),
        dict(hidden=False),
        dict(visible=True),
        dict(omit=True),
        dict(late=True),
        dict(late=1),
        dict(loops=2),
        dict(cpuUs=False),
        dict(budget=True),
        dict(backoff=[20, 50]),
        dict(ok=1),
        dict(abortNs=0),
        dict(elapsedNs=101),
        dict(polls=3),
        dict(lookups=[]),
        dict(spans=[[5, 20, "error"], [60, 85, "return"]]),
        dict(spans=[[5, 61, "retry"], [60, 85, "return"]]),
    ],
)
def test_invalid_driver(bad):
    with pytest.raises(AssertionError):
        command(row() | bad, "ok", 100, 100)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [62, 70, "done", 1],
        [59, 70, "done", True],
        [61, 86, "done", True],
        [70, 69, "done", True],
        [61, 70, "cut", True],
        [61, 70, "error", True],
        [61, 70, "done"],
        [61, True, "done", True],
    ],
)
def test_invalid_lookup(bad):
    r = row()
    r["lookups"][1] = bad
    with pytest.raises(AssertionError):
        command(r, "ok", 100, 100)


DAMAGE = (
    None,
    "host",
    "driver",
    "configured",
    "errors",
    "pending",
    "session",
    "run",
    "clock",
    "seq",
    "ordinal",
    "bool",
    "duplicate",
    "reverse",
    "missing",
    "extra",
    "budget",
    "prefix",
    "expired",
    "requested",
    "calls",
    "outside",
)


@pytest.mark.parametrize("damage", DAMAGE)
def test_id_join(tmp_path, damage):
    session = "c" * 32
    (tmp_path / "step-clock.json").write_bytes(b"[]")
    host: dict[str, Any] = dict(
        run=tmp_path.name,
        clock=sha256(b"[]").hexdigest(),
        session=session,
        configured=True,
        errors=0,
        pending=0,
        rows=[[12, [[0, 4, 100], [1, 8, 100]]]],
    )
    first = row()
    first.update(abortNs=85, ok=False)
    first["spans"][-1][-1] = "cut"
    driver: dict[str, Any] = dict(session=session, rows=[first, row(8)])
    calls = {12: [[0, 1000, "timeout"], [1100, 100, "ok"]]}
    probe = dict(requested_ms=100, calls=2, repeated=1, timeouts=1, measured=1, elapsed_ms=0.001)
    ids = host["rows"][0][1]
    if damage in ("configured", "errors", "pending", "session", "run", "clock"):
        host[damage] = False
    elif damage == "seq":
        host["rows"][0][0] = 13
    elif damage == "ordinal":
        ids[1][0] = 0
    elif damage == "bool":
        ids[1][0] = True
    elif damage == "duplicate":
        ids[1][1] = driver["rows"][1]["id"] = 4
    elif damage == "reverse":
        driver["rows"].reverse()
    elif damage == "missing":
        driver["rows"].pop()
    elif damage == "extra":
        driver["rows"].append(None)
    elif damage == "budget":
        ids[1][2] = 99
    elif damage == "prefix":
        ids[0][2] = first["budget"] = 101
        probe["requested_ms"] = 101
    elif damage == "expired":
        probe["elapsed_ms"] = 0
    elif damage in ("requested", "calls"):
        probe["calls" if damage == "calls" else "requested_ms"] = 0
    for part, doc in (("host", host), ("driver", driver)):
        if damage != part:
            (tmp_path / f"hidden-{part}.json").write_text(json.dumps(doc), encoding="utf-8")
    args = (tmp_path, damage != "outside", {12: "case"}, calls, {"case": probe})
    if not damage:
        assert len(load_polls(*args)[12]) == 2
    else:
        with pytest.raises((AssertionError, ValueError, TypeError, FileNotFoundError)):
            load_polls(*args)


@pytest.mark.parametrize("extended", [True, False])
def test_observer_pairs(tmp_path, monkeypatch, extended):
    seen = []

    def fake(suite, folder, watch, polls):
        seen.append((watch, polls))
        value = len(seen) * 1_000_000
        return (
            "same",
            dict(path=[value] * 44, native=[value] * 44, calls=[1] * 44),
            dict(native=[value] * 6),
        )

    monkeypatch.setattr(save_report, "audit", fake)
    out = save_report.series(None, tmp_path, ("save524" if extended else "save523") + "abcdef12")
    forward = [(False, False), (True, False)]
    if extended:
        forward.append((True, True))
        assert len(out["other_hidden"]) == 6
    assert seen == forward + forward[::-1]
    for key in ("page_minus_plain", "driver_minus_page") if extended else ("observer_minus_plain",):
        assert [x["path"]["median"] for x in out[key].values()] == [1, -1]


def test_driver_and_step_observer(tmp_path, monkeypatch):
    def emit(self, kind, **data):
        return SimpleNamespace(payload=data, seq=1 if kind == "step.start" else 2)

    monkeypatch.setattr(step_clock.EvidenceWriter, "emit", emit)
    writer = object.__new__(step_clock.EvidenceWriter)
    with step_clock.observe(
        tmp_path, SimpleNamespace(_query=lambda: None), detail=True, saves=True, polls=True
    ):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_content('<dialog id="private" open></dialog>')
            page.locator("dialog").wait_for(state="visible")
            page.evaluate("() => document.querySelector('dialog').close()")
            writer.emit("step.start", proof_id="private", step="s1", depth=0)
            page.locator("#private").wait_for(state="hidden", timeout=100)
            writer.emit(
                "step.end",
                proof_id="private",
                step="s1",
                depth=0,
                children=0,
                operation=dict(method="expect_hidden"),
            )
            browser.close()
    calls = native_waits(tmp_path, json.loads((tmp_path / "step-clock.json").read_bytes()))
    probes = dict(measured=1, calls=1, timeouts=0, requested_ms=0, repeated=0, elapsed_ms=0)
    traces = load_polls(tmp_path, True, {2: "case"}, calls, {"case": probes})
    assert breakdown(calls[2], traces[2])["polls"] == 1
    for part in ("driver", "host"):
        assert b"private" not in (tmp_path / f"hidden-{part}.json").read_bytes()
