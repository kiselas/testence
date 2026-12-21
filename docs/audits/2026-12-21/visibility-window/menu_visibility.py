"""Offline visibility costs from the reviewed local menu workflow. No page data emitted."""

import statistics
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

from dish_review import identity, percentile

from testence.engine import Target
from testence.metrics import load_run

DASHBOARD = Target("role", "heading", name="Аналитика", exact=True).describe()
GUEST = Target("role", "heading", name="Учебная кухня", exact=True).describe()
LINKS = {
    "Открыть кабинет владельца в новом контексте": ("dashboard", DASHBOARD),
    "Войти через интерфейс администратора": ("login", DASHBOARD),
    "Войти через форму владельца": ("login", DASHBOARD),
    "Открыть витрину во второй вкладке": ("storefront", GUEST),
}
COUNTS = {"dashboard": 21, "login": 2, "storefront": 8, "other": 84}


def resolve(events):
    by_attempt = defaultdict(list)
    for e in events:
        if e["kind"] in {"step.start", "step.end", "test.waits", "test.end"}:
            by_attempt[identity(e)].append(e)
    assert len(by_attempt) == 23
    result = {}
    for key, group in by_attempt.items():
        starts = [e for e in group if e["kind"] == "step.start"]
        ends = {e["step"]: e for e in group if e["kind"] == "step.end"}
        (waits,) = [e for e in group if e["kind"] == "test.waits"]
        (final,) = [e for e in group if e["kind"] == "test.end"]
        assert final["assurance"] in ("verified", "violated")
        assert len(starts) == len(ends) and {e["step"] for e in starts} == ends.keys()
        visible = waits["by_op"]["expect_visible"]["outcomes"]
        assert set(visible) == {"ok"}
        count = 0
        for i, s in enumerate(starts):
            if not (s["intent"].startswith("expect ") and s["intent"].endswith(" visible")):
                continue
            assert s["intent"] == "expect " + s["target"] + " visible"
            e = ends[s["step"]]
            assert e["status"] == "ok" and e["duration_ms"] > 0
            name, prior = "other", None
            if s["target"].startswith("role='heading'"):
                assert i > 0
                prev = starts[i - 1]
                before = ends[prev["step"]]
                assert before["seq"] < s["seq"] and before["status"] == "ok"
                assert prev["intent"] in LINKS
                name, expected = LINKS[prev["intent"]]
                assert s["target"] == expected
                prior = before["duration_ms"]
            index = (*key[:2], s["step"])
            assert index not in result
            result[index] = (name, e["duration_ms"], prior)
            count += 1
        assert count == visible["ok"]["n"]
    assert Counter(row[0] for row in result.values()) == COUNTS
    return result


def controls(events):
    for fault in ("other heading", "wrong entry", "missing", "failed", "counter"):
        bad = deepcopy(events)
        i = next(
            i for i, e in enumerate(bad) if e["kind"] == "step.start" and e["target"] == DASHBOARD
        )
        s = bad[i]
        if fault == "other heading":
            s.update(target=GUEST, intent="expect " + GUEST + " visible")
        elif fault == "wrong entry":
            next(e for e in reversed(bad[:i]) if e["kind"] == "step.start")["intent"] = "other"
        elif fault == "missing":
            bad.pop(i)
        elif fault == "failed":
            next(e for e in bad[i:] if e["kind"] == "step.end")["status"] = "fail"
        else:
            next(e for e in bad if e["kind"] == "test.waits")["by_op"]["expect_visible"][
                "outcomes"
            ]["ok"]["n"] += 1
        try:
            resolve(bad)
        except AssertionError:
            continue
        raise AssertionError(f"missed {fault}")


def main(suite, numbers):
    previous = None
    pool = defaultdict(list)
    for number in numbers:
        events = load_run(suite / "runs" / ("nd058-" + number))
        rows = resolve(events)
        shape = {k: v[0] for k, v in rows.items()}
        if previous is None:
            controls(events)
            previous = shape
        assert previous == shape
        sums = Counter()
        for name, ms, prior in rows.values():
            pool[name].append((ms, prior))
            sums[name] += ms
        print(number, *[round(sums[k], 1) for k in COUNTS], round(sum(sums.values()), 1))
    for name in COUNTS:
        ms, prev = zip(*pool[name], strict=True)
        print(
            name,
            len(ms),
            "sum mean-per-run median p95",
            *[
                round(v, 1)
                for v in (sum(ms), sum(ms) / len(numbers), statistics.median(ms), percentile(ms))
            ],
            "prior step mean per run",
            round(sum(prev) / len(numbers), 1) if name != "other" else "-",
        )
    print("five corruptions rejected")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
