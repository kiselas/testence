"""Read the closed serial ledger, bound checks and port receipts, without exporting payloads."""

import json
import sys
from collections import Counter
from pathlib import Path

from bundle_plugin import routes

from testence.controls import Control

TARGETS = {
    "first": ("banquets.ru.core-460", "wrong-template-id", "return.selection"),
    "collaboration": ("banquets.ru.core-444", "guest-rollback", "history"),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def audit(suite, output, reverse):
    from stand import compare

    config = load(suite / "testence.json")
    branch = "collaboration" if reverse else "first"
    paired = output.name.startswith("s8294-")
    modes = ("serial", "paired") if paired else ("dev", "built")
    if reverse:
        modes = modes[::-1]
    expected = [f"{output.name}-{mode}-{case}" for case in ("pair", branch) for mode in modes]
    assert load(output / "completed.json") == expected
    assert (
        sum(k == "login" and 200 <= s < 300 for _, k, s in routes(output / "15158.jsonl", 15158))
        == 6
    )
    plan = {}
    for case, (key, _, _) in TARGETS.items():
        assert load(output / f"{case}-validate.json")["valid"] is True
        ready = load(output / f"{case}-prepare.json")
        assert ready["status"] == "ready" and all(c["ok"] is True for c in ready["checks"])
        assert [c["id"] for c in ready["checks"]] == [
            c["id"] for c in config["readiness"]["checks"]
        ]
        plan[key] = ready["plan"]["digest"]
    results = {}
    for mode in modes:
        for case in ("pair", branch):
            name = f"{output.name}-{mode}-{case}"
            folder = output / name
            timing = load(folder / "timing.json")
            info = load(folder / "inspection.json")
            assert info["run_id"] == name and not info["integrity_errors"]
            control = None
            if case != "pair":
                key, inject, field = TARGETS[case]
                control = Control.from_json({"name": inject, **config["controls"][inject]})
            assert info["execution"] == ({"failed": 1} if control else {"passed": 2})
            assert info["assurance"] == ({"violated": 1} if control else {"verified": 2})
            assert timing["code"] == int(control is not None)
            cases, events = compare.serial_cases(suite / "runs" / name, control)
            if paired:
                from bundle_processes import verify

                spans = verify(load(folder / "api.json"), mode)
                print("api", name, {k: round(v, 1) for k, v in spans.items()})
            ids = [key for key, variant in cases]
            assert ids == ([TARGETS[branch][0]] if control else list(plan))
            for (key, variant), result in cases.items():
                assert variant == "default"
                assert (
                    len(result.required)
                    == {"banquets.ru.core-460": 32, "banquets.ru.core-444": 40}[key]
                )
                assert result.plan == plan[key] and result.required == result.observations.keys()
            failures = [
                (e["assertion_id"], e["seq"])
                for e in events
                if e["kind"] == "assertion" and e["outcome"] == "failed"
            ]
            if control:
                delta = compare.control_delta(results[mode]["cases"], cases, control)
                (row,) = delta["variants"]
                assert row["new_failures"] == [key + "." + field] and not row["already_failed"]
                assert [v for v, _ in failures] == row["new_failures"]
            else:
                assert not failures
                phases = [
                    (e["phase"], e["duration_ms"]) for e in events if e["kind"] == "test.phase"
                ]
                assert [k for k, _ in phases] == ["setup", "call", "teardown"] * 2
                totals = {
                    p: round(sum(t for k, t in phases if k == p), 1)
                    for p in ("setup", "call", "teardown")
                }
                for fixture, count in (("_banquet_processes", 1), ("banquet_manager", 2)):
                    (timed,) = [
                        row for row in events[-1]["fixture_timing"] if row["name"] == fixture
                    ]
                    assert timed["setups"] == timed["teardowns"] == count
                    assert not any(
                        timed[p + "_" + reason]
                        for p in ("setup", "teardown")
                        for reason in ("failed", "skipped")
                    )
                    totals[fixture] = round((timed["setup_ns"] + timed["teardown_ns"]) / 1e6, 1)
                print("phases", name, totals, "calls", [t for k, t in phases if k == "call"])
                if paired:
                    totals.update(spans)
                results[mode] = dict(cases=cases, ms=timing["ms"], **totals)
            summary = []
            for port in [15166] if case == "first" else [15166, 15167]:
                traffic = routes(folder / f"{port}.jsonl", port)
                counts = Counter((k, s) for _, k, s in traffic if k != "other")
                if port == 15166:
                    assert (
                        sum(k == "template" and 200 <= s < 300 for _, k, s in traffic)
                        == {"first": 2, "pair": 3, "collaboration": 1}[case]
                    )
                if case != "first":
                    assert (
                        sum(k == "command" and 200 <= s < 300 for _, k, s in traffic)
                        == {15166: 2, 15167: 3}[port]
                    )
                summary.append((port, dict(counts)))
            print(
                name,
                timing["ms"],
                [
                    (k, round(v.ms, 1), len(v.required), dict(Counter(v.declared.values())))
                    for (k, _), v in cases.items()
                ],
                failures,
                summary,
            )
    return results


def main(suite, left, right):
    assert __debug__ and left != right
    sys.path.append(str(suite))
    from stand import compare

    series = [audit(suite, left, False), audit(suite, right, True)]
    modes = ("serial", "paired") if left.name.startswith("s8294-") else ("dev", "built")
    assert all(set(entry) == set(modes) for entry in series)
    old = series[0][modes[0]]["cases"]
    for entry in series:
        for item in entry.values():
            new = item["cases"]
            assert old.keys() == new.keys() and all(old[k].source == new[k].source for k in old)
            review = compare.expectations(old, new)
            assert not review["changes"] and review["same_proof"] == sum(
                len(c.required) for c in old.values()
            )
    for key in (*(k for k in series[0][modes[0]] if k != "cases"), *old):
        baseline, candidate = [
            sum(
                entry[m][key] if isinstance(key, str) else entry[m]["cases"][key].ms
                for entry in series
            )
            for m in modes
        ]
        print(
            key, round(baseline, 1), round(candidate, 1), round(100 * (1 - candidate / baseline), 2)
        )


if __name__ == "__main__":
    main(*[Path(p).resolve() for p in sys.argv[1:]])
