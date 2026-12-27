"""Reconcile the independent driver observations, bound steps and server counts."""

import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import median

from trial import CASES, CHANNEL, DELAYS, PAIRS, REVS

FIELD = "testid='receipt'"
NUMBERS = {hashlib.sha256(str(i).encode()).hexdigest(): i for i in range(CASES)}
INTENTS = [
    "open /form",
    "expect 'Pending' at testid='message'",
    f"expect exact visible value at {FIELD}",
    "fill role='textbox' name='Order'",
    "click role='button' name='Save'",
    f"expect exact visible value at {FIELD}",
    "expect 'Saved' at testid='message'",
]
METHODS = ["expect_value", "fill", "click", "expect_value", "expect_text"]


def read(path):
    return json.loads(path.read_bytes())


def attempts(path):
    for worker in range(4):
        rows = []
        last = 0
        for line in (path / f"run-gw{worker}.jsonl").read_bytes().splitlines():
            e = json.loads(line)
            assert e["worker"] == f"gw{worker}" and e["seq"] > last
            last = e["seq"]
            if not e.get("test"):
                assert e["kind"] not in (
                    "assertion",
                    "step.start",
                    "step.end",
                    "api.request",
                    "oracle",
                    "native.used",
                )
                assert not rows or e["kind"] == "note"
                assert "form_integrity" not in e and "reads_us" not in e
                continue
            assert bool(rows) == (e["kind"] != "test.start")
            rows.append(e)
            if e["kind"] == "test.end":
                yield rows
                rows = []
        assert not rows


def verify(rows, url, *, inline=True, remounted=False):
    first = rows[0]
    number = NUMBERS[first["parameters"]["number"]]
    order = {"order": f"order-{number}"}
    assert rows[-1]["status"] == "passed"
    for e in rows:
        assert e["kind"] != "native.used" and e["case_id"] == "save"
        for key in (
            "run_id",
            "worker",
            "attempt_id",
            "proof_id",
            "variant_id",
            "test",
            "parameters",
            "plan_digest",
            "test_digest",
            "policy_digest",
        ):
            assert first[key] and e[key] == first[key]
    starts, ends, checks, api, oracles = [
        [e for e in rows if e["kind"] == kind]
        for kind in ("step.start", "step.end", "assertion", "api.request", "oracle")
    ]
    assert [s["intent"] for s in starts] == INTENTS
    for i, (start, end) in enumerate(zip(starts, ends, strict=True), 1):
        assert start["step"] == end["step"] == f"s{i}" and end["status"] == "ok"
        assert start["weakenings"] == []
        if i >= 3:
            method = METHODS[i - 3]
            for edge in (start, end):
                op = edge["operation"]
                assert op["method"] == method
                assert op["engine_type"] == "testence.engine.playwright_cdp.PlaywrightCdpEngine"
                assert op["producer"] == f"testence.dsl.steps.Actions.{method}"
            assert end["operation"]["dispatch"] == "returned"
    assert [
        (e["claim_id"], e["assertion_id"], e["oracle_kind"], e.get("step")) for e in checks
    ] == [
        ("field", "before", "ui", "s3"),
        ("field", "after", "ui", "s6"),
        ("visible", "a.visible", "ui", "s7"),
        ("stored", "a.stored", "api", None),
    ]
    assert all(e["outcome"] == "passed" for e in checks)
    for check, end in zip(checks[:2], (ends[2], ends[5]), strict=True):
        assert check["expected"] == dict(
            target=FIELD, exact=True, visible=True, value_from_plan=True
        )
        assert check["actual"] == dict(target=FIELD, matched=True, visible=True)
        if inline:
            assert end["fingerprint_source"] == "visible_value"
        else:
            assert "fingerprint_source" not in end
        assert end["fingerprint"]["testid"] == "receipt" and end["fingerprint"]["tag"] == "input"
    assert checks[2]["expected"] == dict(target="testid='message'", text="Saved", exact=True)
    assert checks[2]["actual"] == dict(target="testid='message'", matched=True)
    assert all(e["url"] == url + "/state" for e in api)
    assert [(e["method"], e["status"]) for e in api] == [
        ("GET", 200),
        ("GET", 200),
        ("DELETE", 204),
        ("GET", 200),
    ]
    assert api[0]["response"]["body"] == api[3]["response"]["body"] == {"order": None}
    (oracle,) = oracles
    assert oracle["ok"] is True and oracle["observation"]["attempts"] == 1
    assert (
        api[1]["response"]["body"]
        == oracle["actual"]
        == checks[3]["expected"]["fields"]
        == checks[3]["actual"]
        == order
    )
    (note,) = [e for e in rows if "reads_us" in e]
    (form,) = [e for e in rows if "form_integrity" in e]
    (closed,) = [e for e in rows if e.get("lifecycle_phase") == "context.close"]
    assert form["kind"] == note["kind"] == "note" and form["form_integrity"] == "ok"
    assert form["form_check_us"] >= 0 and closed["ok"] is True
    events = [api[0]]
    bound = {2: checks[0], 5: checks[1], 6: checks[2]}
    for i, (start, end) in enumerate(zip(starts, ends, strict=True)):
        events.append(start)
        if i in bound:
            events.append(bound[i])
        events.append(end)
        if i == 5:
            events.append(note)
    events.extend([api[1], oracle, checks[3], *api[2:], form, closed])
    assert all(a["seq"] < b["seq"] for a, b in zip(events, events[1:]))
    reads, pauses, gaps = note["reads_us"], note["pauses_us"], note["gaps_us"]
    expected = ["different"] * (len(reads) - 1) + ["matched"]
    if remounted:
        assert ends[2]["fingerprint"]["id"] == "draft"
        assert ends[4]["fingerprint"]["id"] == "replaced"
        assert ends[5]["fingerprint"]["id"] == "filed"
        # A detached former node can be observed just before the new one.
        if len(reads) > 1 and note["states"][-2:] == ["hidden", "matched"]:
            expected[-2] = "hidden"
    assert reads and note["states"] == expected
    assert all(type(v) is int and v >= 0 for v in reads + pauses + gaps)
    assert len(gaps) == len(pauses) < len(reads)
    ms = ends[5]["duration_ms"]
    assert (sum(reads) + sum(pauses)) / 1000 <= ms + 0.1
    return dict(
        number=number,
        delay=DELAYS[number % len(DELAYS)],
        ms=ms,
        reads=len(reads),
        pauses=len(pauses),
        read_ms=sum(reads) / 1000,
        pause_ms=sum(pauses) / 1000,
        requested_ms=sum(gaps) / 1000,
        variant=first["variant_id"],
        worker=first["worker"],
        click=ends[4]["duration_ms"],
    )


def cell(root, name, rev, *, remounted=False, separate=False):
    path = root / name
    data = read(path / "result.json")
    assert data["channel"] == CHANNEL and data["run_id"] == "session-" + name
    pre = json.loads((root / (name + ".log")).read_text().splitlines()[0])
    assert pre["channel"] == CHANNEL and pre["status"] == "ok"
    assert data["ci"] == data["pytest"] == read(path / "ci.json")["final_exit"] == 0
    assert data["verified"] == data["variants"] == data["form_checks"] == CASES
    assert data["counts"] == {
        "POST /login": CASES,
        "GET /form": CASES,
        "POST /save": CASES,
        "GET /state": 3 * CASES,
        "DELETE /state": CASES,
    }
    url = read(path / "testence.json")["base_url"]
    runs = list(attempts(path / "runs" / data["run_id"]))
    rows = sorted(
        (
            verify(
                events, url, inline=(remounted and not separate) or rev in REVS, remounted=remounted
            )
            for events in runs
        ),
        key=lambda r: r["number"],
    )
    assert [r["number"] for r in rows] == list(range(CASES))
    assert len({r["variant"] for r in rows}) == CASES
    assert len({r["worker"] for r in rows}) == 4
    stats = data["timing"]
    assert not stats["issues"] and stats["attempts"] == CASES and len(stats["workers"]) == 4
    assert all(not w["repeated_attempts"] for w in stats["workers"])
    wait = stats["wait_outcomes"]
    assert wait["by_op"]["expect_value"]["ok"]["n"] == 2 * CASES
    fields = wait.get("state_probes", {}).get("expect_value")
    if (remounted and not separate) or rev == REVS[1]:
        assert fields["visible_fields"] == fields["measured"] == 2 * CASES
        assert fields["unmeasured"] == fields["timeouts"] == fields["native"] == 0
        assert fields["mismatches"] == sum(r["reads"] - 1 for r in rows)
        assert fields["repeated"] == sum(r["reads"] > 1 for r in rows)
        assert fields["pauses"] == sum(r["pauses"] for r in rows)
        assert fields["pause_ms"] + 0.1 >= sum(r["pause_ms"] for r in rows)
    else:
        assert not fields
    identity = [data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256")]
    identity.extend([r["variant"] for r in rows])
    return identity, dict(
        pytest=data["clock"]["pytest_ms"], through=data["clock"]["through_ci_ms"], rows=rows
    )


def describe(rows):
    def total(key):
        return round(sum(r[key] for r in rows), 3)

    ms = sorted(r["ms"] for r in rows)
    return dict(
        n=len(rows),
        median=round(median(ms), 2),
        p95=ms[math.ceil(0.95 * len(rows)) - 1],
        maximum=max(ms),
        repeats=sum(r["reads"] > 1 for r in rows),
        **{
            k: total(k)
            for k in ("ms", "read_ms", "pause_ms", "requested_ms", "reads", "pauses", "click")
        },
    )


def report(root, revisions=REVS, pairs=PAIRS):
    times = read(root / "times.json")
    assert len(times) == 2 * pairs
    baseline = None
    all_rows = {rev: [] for rev in revisions}
    diffs = []
    for i in range(pairs):
        metrics = []
        for rev in revisions:
            name = f"p{i}-{rev}"
            identity, data = cell(root, name, rev)
            if baseline is None:
                baseline = identity
            assert baseline == identity
            rows = data.pop("rows")
            all_rows[rev].extend(rows)
            data.update(process=times[name] * 1000, **describe(rows))
            metrics.append(data)
        a, b = metrics
        diff = {
            k: round(b[k] - a[k], 3)
            for k in (
                "process",
                "pytest",
                "through",
                "ms",
                "reads",
                "read_ms",
                "requested_ms",
                "pause_ms",
                "click",
            )
        }
        print(i, "process", round(a["process"], 1), round(b["process"], 1), diff)
        diffs.append(diff)
    print("median differences", {k: round(median(d[k] for d in diffs), 3) for k in diffs[0]})
    for delay in (None, *DELAYS):
        groups = [
            [r for r in all_rows[rev] if delay is None or r["delay"] == delay] for rev in revisions
        ]
        for rev, group in zip(revisions, groups, strict=True):
            print(delay, rev, describe(group))
        a, b = groups
        assert [(r["number"], r["variant"]) for r in a] == [(r["number"], r["variant"]) for r in b]
        print(
            delay,
            "paired median",
            round(median(y["ms"] - x["ms"] for x, y in zip(a, b, strict=True)), 3),
        )
    (root / "summary.json").write_text(
        json.dumps(dict(identity=baseline, deltas=diffs, rows=all_rows), indent=2)
    )


def negative(root, revisions=REVS):
    for fault, status in dict(
        hidden="hidden", replacement="hidden", getter="different", duplicate="ambiguous"
    ).items():
        for rev in revisions:
            path = root / f"{fault}-{rev}"
            receipt = read(path / "ci.json")
            assert not (path / "result.json").exists()
            assert receipt["final_exit"] != 0 and receipt["quality"]["exit_code"] == 10
            assert receipt["test"]["exit_code"] != 0
            samples = []
            for events in attempts(path / "runs" / receipt["run_id"]):
                assert events[-1]["status"] == "failed"
                assert [e["intent"] for e in events if e["kind"] == "step.start"] == INTENTS[:6]
                assert [
                    (e["assertion_id"], e["outcome"]) for e in events if e["kind"] == "assertion"
                ] == [("before", "passed"), ("after", "failed")]
                assert [e["form_integrity"] for e in events if "form_integrity" in e] == ["ok"]
                (note,) = [e for e in events if "states" in e]
                assert note["states"][-1] == status and set(note["states"]) <= {"different", status}
                (end,) = [e for e in events if e["kind"] == "step.end" and e["step"] == "s6"]
                assert end["status"] == "fail"
                ms = end["duration_ms"]
                assert (ms >= 9999) == (fault != "duplicate")
                samples.append((ms, len(note["states"])))
            assert len(samples) == 4
            print(path.name, samples)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    folder = Path(sys.argv[1])
    if len(sys.argv) == 2:
        report(folder)
    else:
        assert sys.argv[2] == "negative"
        negative(folder)
