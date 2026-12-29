"""Join the three clocks. Report timer gaps even when the client sent no command."""

import sys
from pathlib import Path
from statistics import median, quantiles
from unittest.mock import patch

from shift import beats, browser, cycle, receipts

phases = beats.phases


def summary(values):
    return [
        round(x, 2)
        for x in (median(values), quantiles(values, n=20, method="inclusive")[-1], sum(values))
    ]


def align_page(page, name, n, index, line):
    # All page-side times are relative to navigation start. Allow 1 ms
    # for timer quantization. A delayed final evaluate alone gives a weak bound.
    input_at, click_at, submit_at = [t for _, t, _ in page["actions"]]
    nav_start, _, _, dom = page["nav"]
    fetch_start, _, fetch_end = page["fetch"]
    stamp = page["beats"][-1]
    lower = (
        max(
            index[name, "s1", "step.start"] - nav_start,
            index[name, "s2", "step.start"] - input_at,
            index[name, f"s{n + 4}", "step.start"] - click_at,
            line - fetch_end,
            page["start"] - stamp,
        )
        - 1
    )
    upper = (
        min(
            index[name, "s1", "step.end"] - dom,
            index[name, "s2", "step.end"] - input_at,
            index[name, f"s{n + 4}", "step.end"] - submit_at,
            line - fetch_start,
            page["end"] - stamp,
        )
        + 1
    )
    assert lower <= upper, (name, lower, upper)
    return (lower + upper) / 2, (upper - lower) / 2


def check_bounds(page, name, n, index, line):
    for field in ("actions", "fetch", "beats"):
        changed = dict(page)
        if field == "actions":
            changed[field] = [["input", page["actions"][0][1] + 3000, True], *page["actions"][1:]]
        else:
            changed[field] = [v + 3000 for v in page[field]]
        try:
            align_page(changed, name, n, index, line)
        except AssertionError:
            continue
        raise AssertionError(f"accepted shifted {field}")


def challenge_last(path, cases, log, n):
    """The extra previews have the same protection as the original ones."""
    case = "ok-0-0-1"
    step = f"s{n + 3}"
    (i,) = [
        k
        for k, e in enumerate(log)
        if e["test"] == case and e.get("step") == step and e["kind"] == "assertion"
    ]
    assert log[i]["assertion_id"] == f"preview.{n - 1}"
    for fault in ("missing", "api", "duplicate-id", "forged-dispatch"):
        copy = list(log)
        if fault == "missing":
            copy.pop(i)
        elif fault == "api":
            copy[i] = dict(copy[i], oracle_kind="api")
        elif fault == "duplicate-id":
            copy[i] = dict(copy[i], assertion_id=f"preview.{n - 2}")
        else:
            (j,) = [
                k
                for k, e in enumerate(copy)
                if e["test"] == case and e.get("step") == step and e["kind"] == "step.end"
            ]
            event = copy[j]
            copy[j] = dict(
                event, operation=dict(event["operation"], producer="testence.api.ApiClient.get")
            )
        with patch.object(cycle, "lines", return_value=copy), patch("builtins.print"):
            try:
                cycle.verify(path, cases)
                receipts.inspect_receipts(cases, copy)
            except (AssertionError, ValueError):
                continue
        raise AssertionError(f"accepted last preview {fault}")
    print("rejected 4 last-preview mutations", step)


def post_stats(cases, pages, by_step, index, py, n):
    for slow in (False, True):
        group = []
        for c, page in zip(cases[4:44], pages[4:44], strict=True):
            name = c["case"]
            saved = f"s{n + 5}"
            r = by_step[name, saved]
            if (r["wall"] >= 300) != slow:
                continue
            group.append(
                (
                    r["wall"],
                    r["wait"],
                    r["server"],
                    py["posts"][name][0] - index[name, saved, "step.start"],
                    page["fetch"][2] - page["actions"][1][1],
                    index[name, saved, "step.end"] - index[name, f"s{n + 4}", "step.start"],
                )
            )
        if len(group) > 1:
            print(
                "post",
                slow,
                len(group),
                [
                    [round(min(x), 1), *summary(x)[:2], round(max(x), 1)]
                    for x in zip(*group, strict=True)
                ],
            )


def inspect(path):
    py, node, pages = [
        phases.read(path / name) for name in ("python.json", "driver.json", "page.json")
    ]
    cases = phases.lines(path / "cycles.jsonl")
    log = phases.lines(path / "source/run.jsonl")
    (n,) = {c["previews"] for c in cases}
    assert n in (30, 60)
    with patch.object(cycle, "COUNT", n):
        browser.reconcile(path, False)
        receipts.challenge(path)
        challenge_last(path, cases, log, n)
    phases.controls(path)
    for (name, step, kind, *_), e in zip(
        py["steps"], (e for e in log if e["kind"] in ("step.start", "step.end")), strict=True
    ):
        assert (name, step, kind) == (e["test"], e["step"], e["kind"])
    rows = list(phases.intervals(py, node))
    assert len(rows) == 48 * (n + 5)
    phases.wire(rows, py, node, cases, previews=n)
    lo, hi = phases.align(py, node)
    ticks = [t + (lo + hi) / 2 for t in node["beats"]]
    assert ticks and ticks == sorted(ticks)
    index = {(case, step, kind): stamp for case, step, kind, stamp, _ in py["steps"]}
    by_step = {(r["case"], r["step"]): r for r in rows}
    measured = []
    previous = None
    for c, page in zip(cases, pages, strict=True):
        name = c["case"]
        stamps = page["actions"]
        assert [(action, trusted) for action, _, trusted in stamps] == [
            ("input", True),
            ("click", True),
            ("submit", True),
        ]
        times = [t for _, t, _ in stamps]
        assert (
            times == sorted(times)
            and page["nav"] == sorted(page["nav"])
            and page["fetch"] == sorted(page["fetch"])
        )
        beats_raw = page["beats"]
        assert (
            beats_raw == sorted(beats_raw)
            and index[name, f"s{n + 5}", "step.end"] <= page["start"] < page["end"]
        )
        line = py["posts"][name][0]
        shift, radius = align_page(page, name, n, index, line)
        if previous is None:
            check_bounds(page, name, n, index, line)
        last = previous
        previous = (shift, radius)
        if c["mode"] == "free":
            assert not c["pause"]
        else:
            k = 1 if c["mode"].endswith("before") else 2
            a, b = c["pause"]
            assert index[name, f"s{k}", "step.end"] < a < b < index[name, f"s{k + 1}", "step.start"]
            assert all(t <= a or s >= b for _, _, s, _, t in py["calls"])
        if c["fault"] != "ok" or c["i"] < 0:
            continue
        measured.append(c)
        gaps = [(a, b) for a, b in zip(beats_raw, beats_raw[1:]) if b - a >= 300]
        long = sorted((a, a + duration) for a, duration in page["long"])
        for a, b in gaps:
            assert ticks[0] <= a + shift < b + shift <= ticks[-1]
            print(
                "gap",
                path.name,
                name,
                c["mode"],
                *[
                    round(x, 2)
                    for x in (
                        a,
                        a + shift - last[0],
                        a - times[0],
                        b - a,
                        beats.gap(ticks, a + shift, b + shift),
                        phases.overlap(a, b, long),
                        radius + last[1],
                        phases.overlap(a + shift, b + shift, [c["pause"]]) if c["pause"] else 0,
                        int(
                            bool(c["pause"])
                            and c["pause"][0] <= a + shift - radius
                            and b + shift + radius <= c["pause"][1]
                        ),
                    )
                ],
            )
        for number in range(1, n + 6):
            key = f"s{number}"
            r = by_step[name, key]
            if r["wall"] < 300:
                continue
            start = index[name, key, "step.start"]
            end = index[name, key, "step.end"]
            overlap = phases.overlap(start - shift, end - shift, gaps)
            print(
                "slow",
                path.name,
                name,
                c["mode"],
                key,
                *[
                    round(x, 2)
                    for x in (
                        r["wall"],
                        r["outside"],
                        r["pre"] + r["post"],
                        r["node"],
                        r["cdp"],
                        r["gc"],
                        overlap,
                        r.get("wait", 0),
                        r.get("server", 0),
                        page["nav"][-1],
                    )
                ],
                r["calls"],
                r["peak"][1],
            )
    post_stats(cases, pages, by_step, index, py, n)
    for arm in (0, 1):
        batch = [r for r in measured if r["arm"] == arm]
        (mode,) = {r["mode"] for r in batch}
        assert len(batch) == 20
        print(
            "totals",
            path.name,
            mode,
            summary([r["checks"] for r in batch]),
            summary([r["cycle"] for r in batch]),
            "width",
            round(hi - lo, 3),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for path in sys.argv[1:]:
        inspect(Path(path))
