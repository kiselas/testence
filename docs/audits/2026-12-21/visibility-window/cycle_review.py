"""Audit 25 local menu, booklet and touch attempts before comparing their costs."""

import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from dish_review import identity, percentile
from menu_visibility import resolve

from testence.assurance import ui_steps
from testence.comparison import compare_runs
from testence.metrics import load_run

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nextdish-role"))
import check_ids  # noqa: E402
from review import FAILURES  # noqa: E402

MENU = ("test_menu_admin.py::", "test_menu_tags.py::")
EXTRA = {f"test_banquet_template.py::test_banquet_{k}" for k in ("booklet", "touch")}


def groups(events):
    result = defaultdict(list)
    for e in events:
        if e.get("test"):
            result[identity(e)].append(e)
    return result


def reference(suite):
    # The full run used early logins. Its CORE-049 reused an existing session.
    # Require the same claims and outcomes, then take the exact standalone steps from 233.
    base = {}
    for n in (214, 233):
        events = load_run(suite / "runs" / f"nd058-{n}")
        assert not events[-1].get("integrity_errors")
        seen = set()
        for key, group in groups(events).items():
            node = group[0]["nodeid"]
            if not (node.startswith(MENU) or node in EXTRA):
                continue
            assert key[:2] not in seen
            seen.add(key[:2])
            if n == 233:
                assert node.startswith(MENU) and binding(base[key[:2]]) == binding(group)
            base[key[:2]] = group
        assert len(seen) == (25 if n == 214 else 23)
    return base


def binding(group):
    return [
        tuple(
            e.get(k)
            for k in (
                "nodeid",
                "plan_digest",
                "test_digest",
                "policy_digest",
                "assertion_id",
                "claim_id",
                "oracle_kind",
                "outcome",
            )
        )
        for e in group
        if e["kind"] == "assertion"
    ]


def shape(group):
    for e in group:
        if e["kind"] == "step.start":
            assert not e.get("weakenings")
            yield e["kind"], e["step"], e["intent"], e.get("target"), e.get("operation")
        elif e["kind"] == "step.end":
            yield e["kind"], e["step"], e["status"], e.get("operation")
        elif e["kind"] == "native.used":
            yield e["kind"], e["intent"]
        elif e["kind"] == "api.request":
            yield e["kind"], e["method"], e["status"]
        elif e["kind"] == "test.phase":
            yield e["kind"], e["phase"], e["status"]
        elif e["kind"] == "net" and e["nodeid"] in EXTRA:
            yield (
                e["kind"],
                Counter((x["origin"], x["method"], x["status"]) for x in e["mutations"]),
            )
        elif e["kind"] == "assertion":
            yield e["kind"], e["assertion_id"], e.get("step")


def inspect(events, base):
    assert events[-1]["run_status"] == "failed" and not events[-1].get("integrity_errors")
    attempts = groups(events)
    assert len(attempts) == len(base) == 25
    assert {k[:2] for k in attempts} == base.keys()
    clicks, durations, failed = {}, {}, {}
    total = Counter()
    expected_changes = set()
    menu = []
    for key, group in attempts.items():
        ref = base[key[:2]]
        assert binding(ref) == binding(group)
        expected = {
            e["assertion_id"]: check_ids.exact(e["expected"])
            for e in ref
            if e["kind"] == "assertion"
        }
        assert list(shape(ref)) == list(shape(group))
        (end,) = [e for e in group if e["kind"] == "test.end"]
        assert end["nodeid"] == ref[0]["nodeid"]
        assert end["assurance"] == ("violated" if key[0].endswith("core-041") else "verified")
        if end["nodeid"].startswith(MENU):
            menu.extend(group)
        durations[key[:2]] = end["duration_ms"]
        assert math.isfinite(end["duration_ms"]) and end["duration_ms"] > 0
        starts = {}
        ui = set()
        for e in group:
            code = e["kind"]
            total[code] += 1
            if code == "step.start":
                assert e["step"] not in starts
                starts[e["step"]] = e
            elif code == "step.end":
                start = starts.pop(e["step"])
                assert start["seq"] < e["seq"]
                if start.get("operation", {}).get("method") == "click":
                    assert e["status"] == "ok" and e["operation"]["dispatch"] == "returned"
                    clicks[(*key[:2], e["step"])] = e.get("fingerprint")
            elif code == "assertion":
                if expected[e["assertion_id"]] != check_ids.exact(e["expected"]):
                    expected_changes.add(e["assertion_id"])
                total[e["oracle_kind"]] += 1
                if e["oracle_kind"] == "ui":
                    ui.add(e["assertion_id"])
                if e["outcome"] == "failed":
                    failed[e["assertion_id"]] = e["oracle_kind"]
            elif code == "api.request":
                assert e["status"] == 200
        assert not starts and set(ui_steps(group)) == ui
    assert total["api.request"] == 69 and total["native.used"] == 22
    assert expected_changes == {check_ids.PREFIX + f for f in check_ids.FIELDS}
    assert total["test.phase"] == 75 and total["net"] == 25
    assert total["step.start"] == total["step.end"] == 903
    assert (total["ui"], total["api"], total["custom"]) == (115, 23, 49)
    assert total["assertion"] == 187 and failed == FAILURES and len(clicks) == 210
    headings = {k: v + t for k, (p, v, t) in resolve(menu).items() if p != "other"}
    assert len(headings) == 31
    return clicks, durations, headings


def prepared(suite, run, base):
    folder = suite / ".local" / "preflight" / run
    config = json.loads((suite / "testence.json").read_text(encoding="utf-8-sig"))["readiness"]
    expected = [(c["id"], c["type"]) for c in config["checks"]]
    files = sorted(folder.glob("*-prepare.json"))
    assert len(files) == len(list(folder.glob("*-validate.json"))) == 65
    checks = Counter()
    digests = {}
    timings = Counter()
    for path in files:
        r = json.loads(path.read_text(encoding="utf-8"))
        v = json.loads(
            path.with_name(path.name.removesuffix("-prepare.json") + "-validate.json").read_text(
                encoding="utf-8"
            )
        )
        assert v["valid"] is True and v["project_id"] == "nextdish"
        assert r["plan"] == {"id": v["id"], "digest": v["digest"]}
        assert r["status"] == "ready" and all(c["ok"] is True for c in r["checks"])
        assert [(c["id"], c["type"]) for c in r["checks"]] == expected
        checks.update(c["type"] for c in r["checks"])
        timings.update(r["timings"])
        assert sorted(v["scenarios"]) == sorted(z["id"] for z in r["scenarios"])
        for z in r["scenarios"]:
            assert z["status"] == "ready" and not z["blockers"]
            assert z["checks"] and z["checks"] == config["scenarios"][z["id"]]
            assert z["id"] not in digests
            digests[z["id"]] = v["digest"]
    assert checks == {"http": 1300, "env": 390}
    assert len(digests) == 134 and digests.keys() == config["scenarios"].keys()
    assert all(digests[k[0]] == g[0]["plan_digest"] for k, g in base.items())
    print(run, "checks ms", round(timings["checks_ms"], 1))
    return digests


def controls(events, base):
    tests = [
        ("test.end", "variant_id", "wrong", None),
        ("test.end", "assurance", "verified", "041"),
        ("step.start", "target", "wrong", "453"),
        ("step.end", "status", "fail", "454"),
        ("assertion", "claim_id", "wrong", "453"),
        ("assertion", "oracle_kind", "api", "037"),
        ("assertion", "step", "s9999", "454"),
        ("assertion", "outcome", "failed", "454"),
        ("assertion", "expected", {"wrong": True}, "454"),
        ("assertion", "plan_digest", "wrong", "453"),
        ("native.used", "intent", "wrong", "454"),
        ("test.phase", None, None, "453"),
        ("net", "mutations", [], "454"),
        ("api.request", "status", 429, None),
        ("api.request", None, None, "453"),
        ("assertion", None, None, "041"),
    ]
    for kind, field, value, case in tests:
        i = next(
            i
            for i, e in enumerate(events)
            if e["kind"] == kind and (case is None or e["case_id"].endswith(case))
        )
        bad = events.copy()
        if field:
            assert events[i].get(field) != value
            bad[i] = {**events[i], field: value}
        else:
            del bad[i]
        try:
            inspect(bad, base)
        except (AssertionError, KeyError, ValueError):
            continue
        raise AssertionError(f"accepted {kind} {field}")
    print("rejected", len(tests), "corruptions")


def describe(durations, headings):
    menu = [v for k, v in durations.items() if not k[0].endswith(("453", "454"))]
    extra = {k[0][-3:]: v for k, v in durations.items() if k[0].endswith(("453", "454"))}
    assert len(menu) == 23 and extra.keys() == {"453", "454"}
    print(
        "menu ms",
        round(sum(menu), 1),
        "extra ms",
        extra,
        "case p95",
        percentile(durations.values()),
    )
    print(
        "headings ms",
        round(sum(headings.values()), 1),
        "p95",
        round(percentile(headings.values()), 1),
    )


def cycle(suite, run, mode):
    root = suite / ".local"
    lines = (root / f"{run}-times.log").read_text(encoding="utf-8-sig").splitlines()
    phases = [line.split() for line in lines]
    assert [p[0] for p in phases] == [mode, "before", "prepared", "cleared", "exit-1", "inspected"]
    t = [int(p[1]) for p in phases]
    assert 0 <= t[0] < t[1] < t[2] < t[3] < t[4] < t[5]
    waits = []
    for phase, limit in (("before", 282001), ("after", 18000)):
        text = (root / f"{run}-{phase}.log").read_text(encoding="utf-8-sig").strip()
        match = re.fullmatch(
            r"Waiting (\d+) ms (?:before read-only preparation|for local login counters to expire)",
            text,
        )
        assert not text or match
        waits.append(int(match[1]) if match else 0)
        assert waits[-1] <= limit
    assert waits[0] < t[1] and waits[1] < t[3] - t[2]
    print(
        run,
        "waits",
        waits,
        "prep",
        t[2] - t[1],
        "cleared",
        t[3],
        "runner",
        t[4] - t[3],
        "inspect",
        t[5] - t[4],
        "cycle",
        t[5],
        "minus sleeps",
        t[5] - sum(waits),
    )


def review(suite, pairs, *, candidate_mode="built"):
    assert candidate_mode in ("dev", "built")
    assert pairs and len(set(pairs)) == len(pairs)
    base = reference(suite)
    changes = []
    baseline = None
    for old, new in zip(pairs[::2], pairs[1::2], strict=True):
        sides = []
        paths = []
        for n in (old, new):
            run = f"nd058-{n}"
            cycle(suite, run, "dev" if n == old else candidate_mode)
            paths.append(suite / "runs" / run)
            documents = prepared(suite, run, base)
            if baseline is None:
                baseline = documents
            assert baseline == documents
            events = load_run(paths[-1])
            assert events[-1]["run_id"] == run
            result = inspect(events, base)
            for e in events:
                if e.get("nodeid") in EXTRA and e["kind"] == "test.phase":
                    print("banquet", e["case_id"][-3:], e["phase"], e["duration_ms"])
            check_ids.identifiers(
                check_ids.extract(suite / "runs" / "nd058-233"), check_ids.extract(paths[-1])
            )
            controls(events, base)
            sides.append(result)
            describe(*result[1:])
        left, right = sides
        for a, b in zip(left, right, strict=True):
            assert a.keys() == b.keys()
        assert left[0] == right[0], "click fingerprints differ"
        for name, a, b in zip(("cases", "headings"), left[1:], right[1:], strict=True):
            print(name, "faster", sum(a[k] > b[k] for k in a), "of", len(a))
        report = compare_runs(*paths)
        for key in ("baseline", "current"):
            assert report[key]["observed"] == report[key]["required"] == 187
        print("strict differences", old, new, report["counts"])
        changes.extend(report["changes"])
    assert not changes, "changed assertions or variants"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("pairs", type=int, nargs="+")
    parser.add_argument("--candidate-mode", choices=("built", "dev"), default="built")
    args = parser.parse_args()
    review(args.suite, args.pairs, candidate_mode=args.candidate_mode)
