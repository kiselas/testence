"""Exercise masked pytest names and full test retries on four local Chromium workers."""

import argparse
from collections import Counter
from itertools import permutations
from pathlib import Path
from time import perf_counter

from live import HOOK, PLAN, SETTINGS, SOURCE, check_observations, expected, run, variant, write

from testence.evidence.reader import read_run_ledgers
from testence.evidence.reconcile import reconcile_events
from testence.export import LoadedRun
from testence.metrics import load_run

WIDTHS = list(range(300, 312))
# Deliberately break the first whole attempt. One branch stays broken after
# the repeat, so an unrelated pass cannot turn its outcome green.
FAULT = """
    sentinel=Path(f"first-{width}")
    first=not sentinel.exists()
    sentinel.touch()
    broken = first or (Path("persistent").exists() and width==300)
"""


def launch(root, persistent):
    root.mkdir()
    write(root / "expected.json", expected(WIDTHS))
    write(root / "widths.json", WIDTHS)
    write(root / "plan.json", PLAN)
    write(root / "testence.json", SETTINGS)
    original = '    broken = testence_control is not None and testence_control.name == "drop-save"'
    assert SOURCE.count(original) == 1
    (root / "test_session_forms.py").write_text(SOURCE.replace(original, FAULT), encoding="utf-8")
    (root / "conftest.py").write_text(HOOK, encoding="utf-8")
    if persistent:
        (root / "persistent").touch()
    start = perf_counter()
    code, output = run(
        root,
        "--testence-headless",
        "--testence-browser-reuse",
        "--dist",
        "load",
        "--testence-reruns=1",
        workers=4,
    )
    (root / "pytest.log").write_text(output, encoding="utf-8")
    (path,) = (root / "runs").iterdir()
    print("run", path.name, code, round(perf_counter() - start, 3), flush=True)
    assert code == int(persistent)
    return path


def inspect(path, persistent):
    raw = read_run_ledgers(path)
    starts = [e for e in raw if e["kind"] == "test.start"]
    ends = [e for e in raw if e["kind"] == "test.end"]
    cases = [e for e in raw if e["kind"] == "collection.end"]
    print(
        "workers",
        Counter(e["worker"] for e in starts),
        "labels",
        len({e["test"] for e in starts}),
        "collections",
        [(e["worker"], len(e.get("cases", []))) for e in cases],
        flush=True,
    )
    print("raw", Counter((e["status"], bool(e.get("rerun"))) for e in ends), flush=True)
    result = LoadedRun.from_events(load_run(path), path)
    print(
        "report",
        len(result.tests),
        Counter((t.status, t.assurance) for t in result.tests),
        "errors",
        len(result.integrity_errors),
        flush=True,
    )
    expected_ids = {variant(w) for w in WIDTHS}
    assert len(starts) == len(ends) == 24
    assert {e["variant_id"] for e in starts} == expected_ids
    assert len({e["test"] for e in starts}) == 1
    assert len(cases) == 4 and all(len(e["cases"]) == 12 for e in cases)
    assert not result.integrity_errors
    assert len(result.tests) == 12 and {t.variant_id for t in result.tests} == expected_ids
    for t in result.tests:
        bad = persistent and t.variant_id == variant(300)
        assert t.flaky is (not bad)
        assert len(t.reruns) == 1
        previous = t.reruns[0]
        assert previous.variant_id == t.variant_id and previous.proof_id != t.proof_id
        assert (previous.status, previous.assurance) == ("failed", "violated")
        assert (t.status, t.assurance) == (
            ("failed", "violated") if bad else ("passed", "verified")
        )
    assert not any(e["kind"] in {"api.request", "native.used"} for e in raw)
    clicks = Counter(
        e["proof_id"]
        for e in raw
        if e["kind"] == "step.end"
        and e.get("operation", {}).get("method") == "click"
        and e["status"] == "ok"
    )
    assert clicks == Counter(e["proof_id"] for e in starts)
    for negative in (True, False):
        ids = {e["proof_id"] for e in ends if (e["status"] == "failed") == negative}
        assert len(ids) == 12 + (int(persistent) if negative else -int(persistent))
        check_observations([e for e in raw if e.get("proof_id") in ids], negative)
    return raw


def audit(raw):
    shards = {e["worker"]: [] for e in raw if e["kind"] == "test.start"}
    assert len(shards) == 4
    controller = []
    for e in raw:
        shards.get(e["worker"], controller).append(e)
    for order in permutations(shards.values()):
        end = reconcile_events(controller + [e for batch in order for e in batch])[-1]
        assert (end["run_status"], end["passed"], end["reruns"]) == ("passed", 12, 12)
        assert not end.get("integrity_errors")
    print("verified 24 orders")
    detected = Counter()
    finals = [i for i, e in enumerate(raw) if e["kind"] == "test.end" and not e.get("rerun")]
    for offset, i in enumerate(finals):
        vid = raw[i]["variant_id"]
        first, last = [
            e["proof_id"] for e in raw if e["kind"] == "test.start" and e["variant_id"] == vid
        ]
        for name, ids in (("variant", {first, last}), ("history", {first}), ("repeat", {last})):
            projection = reconcile_events([e for e in raw if e.get("proof_id") not in ids])
            end = projection[-1]
            if name == "variant":
                missing = [e["variant_id"] for e in projection if e.get("status") == "not_run"]
                ok = missing == [vid] and end["not_run"] == 1 and end["passed"] == 11
            else:
                ok = bool(end.get("integrity_errors"))
            detected[name] += int(end["run_status"] == "incomplete" and ok)
        j = finals[offset - 1]
        swap = raw.copy()
        for dest, src in ((i, j), (j, i)):
            swap[dest] = dict(
                raw[src], **{k: raw[dest][k] for k in ("worker", "ts", "seq", "event_id")}
            )
        end = reconcile_events(swap)[-1]
        detected["swap"] += int(
            end["run_status"] == "incomplete" and bool(end.get("integrity_errors"))
        )
    print("verified defects", dict(detected), flush=True)
    assert set(detected.values()) == {12}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--persistent", action="store_true")
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args()
    if args.read:
        (directory,) = (args.out / "runs").iterdir()
    else:
        directory = launch(args.out, args.persistent)
    events = inspect(directory, args.persistent)
    if not args.persistent:
        audit(events)
