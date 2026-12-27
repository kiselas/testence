"""Compare completed session_scale.py pairs, checking every binding before timing."""

import argparse
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


_CONTEXT = ("context.create", "page.create", "context.close")
_EVIDENCE = {"step.start", "step.end", "api.request", "oracle", "assertion"}


def check_attempt(events, order, state_url, reuse, check_form=False):
    """Check the fixed scenario before accepting its timings."""
    first, last = events[0], events[-1]
    assert first["kind"] == "test.start" and last["kind"] == "test.end"
    assert first["proof_id"] and all(
        e["proof_id"] == first["proof_id"]
        and e["variant_id"] == first["variant_id"]
        and e["parameters"]["number"] == first["parameters"]["number"]
        for e in events
    )
    lifecycle = [e for e in events if e.get("lifecycle_phase") in (*_CONTEXT, "context.fresh")]
    assert all(e["ok"] is True for e in lifecycle)
    assert [e["lifecycle_phase"] for e in lifecycle] == (
        ["context.fresh"] * int(reuse) + list(_CONTEXT)
    )
    proof = [e for e in events if e["kind"] in _EVIDENCE]
    assert [e["kind"] for e in proof] == [
        "api.request",
        *(["step.start", "step.end"] * 4),
        "step.start",
        "assertion",
        "step.end",
        "api.request",
        "oracle",
        "assertion",
        "api.request",
        "api.request",
    ]
    assert lifecycle[-2]["seq"] < proof[0]["seq"] < proof[-1]["seq"] < lifecycle[-1]["seq"]
    notes = [e for e in events if "form_integrity" in e]
    assert len(notes) == int(check_form)
    if check_form:
        note = notes[0]
        assert note["kind"] == "note" and note["form_integrity"] == "ok"
        assert type(note.get("form_check_us")) is int and note["form_check_us"] >= 0
        assert proof[-1]["seq"] < note["seq"] < lifecycle[-1]["seq"]
    starts = [e for e in proof if e["kind"] == "step.start"]
    ends = [e for e in proof if e["kind"] == "step.end"]
    assert [e["intent"] for e in starts] == [
        "open /form",
        "expect 'Pending' at testid='message'",
        "fill role='textbox' name='Order'",
        "click role='button' name='Save'",
        "expect 'Saved' at testid='message'",
    ]
    for i, (start, end) in enumerate(zip(starts, ends, strict=True), 1):
        assert start["step"] == end["step"] == f"s{i}"
        assert start["weakenings"] == [] and end["status"] == "ok"
    assert all(not e.get("operation") for e in starts[:2] + ends[:2])
    for start, end, method in zip(
        starts[2:], ends[2:], ("fill", "click", "expect_text"), strict=True
    ):
        for step in (start, end):
            operation = step["operation"]
            assert operation["method"] == method
            assert operation["producer"] == f"testence.dsl.steps.Actions.{method}"
            assert operation["engine_type"] == "testence.engine.playwright_cdp.PlaywrightCdpEngine"
        assert end["operation"]["dispatch"] == "returned"
    visible, stored = [e for e in proof if e["kind"] == "assertion"]
    assert visible["step"] == "s5" and visible["oracle_kind"] == "ui"
    assert stored["oracle_kind"] == "api"
    requests = [e for e in proof if e["kind"] == "api.request"]
    assert all(e["url"] == state_url for e in requests)
    assert [(e["method"], e["status"]) for e in requests] == [
        ("GET", 200),
        ("GET", 200),
        ("DELETE", 204),
        ("GET", 200),
    ]
    before, saved, _, empty = requests
    assert before["response"]["body"] == empty["response"]["body"] == {"order": None}
    (oracle,) = [e for e in proof if e["kind"] == "oracle"]
    assert oracle["ok"] is True and oracle["oracle_kind"] == "api"
    assert oracle["observation"]["attempts"] == 1 and oracle["observation"]["outcome"] == "passed"
    assert saved["response"]["body"] == oracle["actual"] == stored["actual"] == {"order": order}


def checked_events(ledger, worker, orders, state_url, reuse, owner_pages, check_form=False):
    """Keep only one active test in memory. Worker startup has no test of its own."""
    owner = []
    attempt = []
    previous = 0
    for line in ledger:
        e = json.loads(line)
        assert e["worker"] == worker and e["seq"] > previous
        previous = e["seq"]
        kind = e["kind"]
        phase = e.get("lifecycle_phase")
        if not e.get("test"):
            assert "form_integrity" not in e
            assert kind not in _EVIDENCE and kind not in ("test.start", "test.end")
            if phase in _CONTEXT:
                assert reuse and e["ok"] is True
                owner.append(phase)
            continue
        if kind == "test.start":
            assert not attempt
        else:
            assert attempt
        if (
            kind in _EVIDENCE
            or "form_integrity" in e
            or kind in ("test.start", "test.end")
            or phase in (*_CONTEXT, "context.fresh")
        ):
            attempt.append(e)
            if kind == "test.end":
                check_attempt(
                    attempt, orders[e["parameters"]["number"]], state_url, reuse, check_form
                )
                attempt = []
            yield e
    assert not attempt and owner in ([], list(_CONTEXT))
    owner_pages.append(int(bool(owner)))


def check_totals(starts, n, owner_pages):
    assert len(owner_pages) == 4 and len(set(owner_pages)) == 1
    assert all(starts[phase] == n + sum(owner_pages) for phase in _CONTEXT)


def inspect_run(root, n, *, reuse=True, channel=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for the session audit")
    result = json.loads((root / "result.json").read_text(encoding="utf-8"))
    assert result.get("channel") == channel, "use --compare-channel for channel runs"
    check_form = "form_checks" in result
    if check_form:
        assert type(result["form_checks"]) is int and result["form_checks"] == n
    report = result["timing"]
    assert result["pytest"] == result["ci"] == 0
    assert result["variants"] == result["verified"] == report["attempts"] == n
    assert result["counts"] == {
        "POST /login": n,
        "GET /state": 3 * n,
        "GET /form": n,
        "POST /save": n,
        "DELETE /state": n,
    }
    workers = report["workers"]
    assert not report["issues"] and len(workers) == 4
    assert not any(w["repeated_attempts"] for w in workers)
    starts = {op["name"]: op["n"] for op in report["lifecycle"]}
    assert starts["browser.launch"] == starts["driver.start"] == (4 if reuse else n)
    assert starts.get("context.fresh", 0) == (n if reuse else 0)
    orders = {digest(str(i)): f"order-{i}" for i in range(n)}
    variants = {}
    seen = Counter()
    revisions = set()
    starts_ms = {}
    pages = {}
    durations = {}
    folder = root / "runs" / result["run_id"]
    state_url = (
        json.loads((root / "testence.json").read_text(encoding="utf-8"))["base_url"] + "/state"
    )
    owner_pages = []
    paths = sorted(folder.glob("run-*.jsonl"))
    assert [p.name for p in paths] == [f"run-gw{i}.jsonl" for i in range(4)]
    for i, path in enumerate(paths):
        with path.open(encoding="utf-8") as ledger:
            for e in checked_events(
                ledger, f"gw{i}", orders, state_url, reuse, owner_pages, check_form
            ):
                if e["kind"] == "test.end":
                    assert e["status"] == "passed" and e["variant_id"] not in durations
                    durations[e["variant_id"]] = e["duration_ms"]
                if e["kind"] == "test.start":
                    assert e["variant_id"] not in starts_ms
                    starts_ms[e["variant_id"]] = round(
                        datetime.fromisoformat(e["ts"]).timestamp() * 1000
                    )
                if e.get("test") and e.get("lifecycle_phase") == "page.create":
                    assert e["variant_id"] not in pages
                    pages[e["variant_id"]] = e["duration_ms"]
                if e["kind"] != "assertion":
                    continue
                number = e["parameters"]["number"]
                order = orders[number]
                assert e["case_id"] == "save" and e["outcome"] == "passed"
                assert variants.setdefault(number, e["variant_id"]) == e["variant_id"]
                revisions.add((e["plan_digest"], e["test_digest"], e["policy_digest"]))
                if e["oracle_kind"] == "ui":
                    assert e["expected"] == {
                        "target": "testid='message'",
                        "text": "Saved",
                        "exact": True,
                    }
                    assert e["actual"] == {"target": "testid='message'", "matched": True}
                else:
                    assert e["expected"]["fields"] == e["actual"] == {"order": order}
                seen[number, e["oracle_kind"], e["claim_id"], e["assertion_id"]] += 1
    # Before lazy worker startup, each reused browser also opened one idle page.
    # Require explicit records on all four workers before counting those pages.
    check_totals(starts, n, owner_pages)
    assert seen == Counter(
        (number, oracle, claim, "a." + claim)
        for number in orders
        for oracle, claim in (("ui", "visible"), ("api", "stored"))
    )
    assert len(set(variants.values())) == n and len(revisions) == 1
    assert set(variants.values()) == starts_ms.keys() == pages.keys() == durations.keys()
    # Approximate density of test starts, not exact overlap of nested page calls.
    times = sorted(starts_ms.values())
    groups = [[] for _ in workers]
    for variant, t in starts_ms.items():
        others = bisect_right(times, t + 100) - bisect_left(times, t - 100) - 1
        groups[others].append(pages[variant])
    assert digest(json.dumps(sorted(variants.values()))) == result["variant_sha256"]
    identity = {
        "bindings_sha256": digest(json.dumps(sorted(variants.items()))),
        "revisions": list(revisions.pop()),
        "counts": result["counts"],
        "assertions": sum(seen.values()),
        "verified_variants": n,
        **({"form_checks": n} if check_form else {}),
    }

    def ms(key):
        return [w[key] for w in workers]

    row = {
        "id": result["run_id"],
        "pytest_seconds": result["seconds"],
        "controller_ms": report["wall_ms"],
        "worker_attempts": ms("attempts"),
        "worker_first_ms": ms("first_decile_p50_ms"),
        "worker_last_ms": ms("last_decile_p50_ms"),
        "worker_p95_ms": ms("p95_ms"),
        "worker_total_ms": ms("attempt_ms"),
        "finish_gap_ms": max(ms("finished_before_last_ms")),
        "nearby_starts": [
            {"others": i, "n": len(g), "page_p50_ms": round(median(g), 1) if g else None}
            for i, g in enumerate(groups)
        ],
        "phases_ms": report["phases_ms"],
        "outside_attempt_ms": report["outside_attempt_ms"],
        "attempt_overhead_ms": report["attempt_overhead_ms"],
        "operations_ms": {op["name"]: op["ms"] for op in report["operations"]},
        "lifecycle_ms": {
            op["name"]: op["ms"]
            for op in report["lifecycle"]
            if op["name"]
            in (
                "page.create",
                "context.fresh",
                "auth",
                "context.close",
                "driver.start",
                "driver.stop",
                "browser.launch",
                "browser.process_close",
            )
        },
    }
    if channel:
        p95 = math.ceil(n * 0.95) - 1
        row.update(
            channel=channel,
            page_p50_ms=median(pages.values()),
            page_p95_ms=sorted(pages.values())[p95],
            page_total_ms=round(sum(pages.values()), 1),
            attempt_p95_ms=sorted(durations.values())[p95],
        )
    return identity, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pairs", type=int, default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--compare-reuse", action="store_true", help="compare fresh and reused browsers on 40 cases"
    )
    mode.add_argument(
        "--compare-offset", action="store_true", help="compare initial worker offsets on 120 cases"
    )
    mode.add_argument(
        "--compare-channel",
        type=int,
        choices=(120, 1000),
        help="compare Chromium and Headless Shell",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pairs = []
    identity = None
    before, after = ("fresh", "reuse") if args.compare_reuse else ("base", "opt")
    cases = 40 if args.compare_reuse else 1000
    if args.compare_offset:
        before, after, cases = "together", "offset", 120
    channels = {}
    if args.compare_channel:
        before, after, cases = "full", "shell", args.compare_channel
        channels = {"full": "chromium", "shell": "chromium-headless-shell"}
    for i in range(1, args.pairs + 1):
        pair = {}
        for arm in (before, after):
            fingerprint, row = inspect_run(
                args.root / f"ui-{arm}-{i}", cases, reuse=arm != "fresh", channel=channels.get(arm)
            )
            if identity is None:
                identity = fingerprint
            assert fingerprint == identity
            pair[arm] = row
        pair["saving_pct"] = round(
            100 * (1 - pair[after]["pytest_seconds"] / pair[before]["pytest_seconds"]), 2
        )
        pairs.append(pair)
    data = {
        "per_run": identity,
        "pairs": pairs,
        "median_saving_pct": median(p["saving_pct"] for p in pairs),
    }
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
