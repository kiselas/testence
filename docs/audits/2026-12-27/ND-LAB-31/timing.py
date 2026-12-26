"""Join renderer task intervals to timer gaps and bound the observed DOM-to-assertion lag."""

import sys
from pathlib import Path
from statistics import median, quantiles

import slices  # imports the pinned ND-LAB-30 harness

phases = slices.shift.beats.phases
import report_times as times  # noqa: E402


def stats(xs):
    return [
        round(x, 2)
        for x in (min(xs), median(xs), quantiles(xs, n=20, method="inclusive")[-1], max(xs))
    ]


def bounds(py, index, pages, cases):
    result = []
    for c, page in zip(cases, pages, strict=True):
        name = c["case"]
        shift, radius = times.align_page(page, name, 30, index, py["posts"][name][0])
        (changed,) = page["changed"]
        assert 0 < page["anchor"] < page["actions"][0][1]
        assert page["actions"][1][1] <= page["fetch"][2] <= changed + 1 <= page["beats"][-1] + 1
        if c["fault"] == "wrong-ui":
            assert not c["returned"]
        else:
            (end,) = c["returned"]
            assert index[name, "s35", "step.start"] < end < index[name, "s35", "step.end"]
            assert changed + shift - radius <= end
        result.append((shift, radius))
    return result


def clocks(batches, pages, alignments):
    assert len(batches) == 12 and all(len(b["markers"]) == 4 for b in batches)
    markers = [m for b in batches for m in b["markers"]]
    timestamps = [t for _, _, t in markers]
    assert timestamps == sorted(set(timestamps))
    centers = []
    for (_, _, t), page, (shift, radius) in zip(markers, pages, alignments, strict=True):
        # Trace timestamps are microseconds. Allow 1 ms around the page mark.
        mid = shift + page["anchor"] - t / 1000
        centers.append((mid - radius - 1, mid + radius + 1))
    lo = max(x for x, _ in centers)
    hi = min(y for _, y in centers)
    assert lo <= hi, (lo, hi)
    return (lo + hi) / 2, (hi - lo) / 2


def match(batch, mark, page, a, b):
    # A single longest intersection avoids double-counting nested tasks.
    pid, tid, start = mark
    found = []
    for p, t, ts, length, cpu, name, source, *unit in batch["events"]:
        if (p, t) != (pid, tid):
            continue
        x = (ts - start) / 1000 + page["anchor"]
        y = x + length / 1000
        overlap = min(y, b) - max(x, a)
        if overlap > 0:
            found.append((overlap, length, cpu, name, source, x - a, y - b, *unit))
    if not found:
        return ["absent"]
    hit = max(found, key=lambda r: r[0])
    overlap, length, cpu, name, source, start_delta, end_delta, *unit = hit
    return [
        round(overlap, 2),
        round(length / 1000, 2),
        round(cpu / 1000, 2) if cpu is not None else None,
        name,
        source,
        round(start_delta, 2),
        round(end_delta, 2),
        *unit,
    ]


def slow_tasks(batches, delta, index, cases):
    for i, batch in enumerate(batches):
        for _, _, ts, duration, cpu, kind, func, *unit in batch["events"]:
            if duration < 300000 or kind != "ThreadControllerImpl::RunTask":
                continue
            start = ts / 1000 + delta
            end = start + duration / 1000
            covered = []
            for c in cases[i * 4 : i * 4 + 4]:
                name = c["case"]
                for k in range(1, 36):
                    key = f"s{k}"
                    a = index[name, key, "step.start"]
                    b = index[name, key, "step.end"]
                    overlap = min(b, end) - max(a, start)
                    if overlap > 0:
                        covered.append((name, key, round(b - a, 1), round(overlap, 1)))
            print(
                "task",
                func,
                *unit,
                round(duration / 1000, 2),
                None if cpu is None else round(cpu / 1000, 2),
                covered,
            )


def verify_batches(batches, commands):
    expected = ["Tracing.start", "Tracing.end"] * 12 if commands else []
    assert commands == expected and len(commands) == 2 * len(batches)
    for batch in batches:
        threads = {tuple(m[:2]) for m in batch["markers"]}
        assert batch["events"] and len(batch["events"]) <= batch["count"]
        for pid, tid, ts, duration, cpu, kind, func, *unit in batch["events"]:
            assert (pid, tid) in threads and ts > 0 and duration >= 5000
            assert cpu is None or cpu >= 0
            assert kind == slices.safe(kind) and func == slices.safe(func)
            assert not unit or unit == [slices.unit({"args": {"src_file": unit[0]}})]


def check_trace(batches, node):
    commands = [
        method for _, method, _, _ in node["cdp"] if method in {"Tracing.start", "Tracing.end"}
    ]
    verify_batches(batches, commands)
    if batches:
        wrong_thread = [dict(b) for b in batches]
        first, *rest = batches[0]["events"]
        wrong_thread[0]["events"] = [[-1, *first[1:]], *rest]
        for altered in ([], wrong_thread):
            try:
                verify_batches(altered, commands)
            except AssertionError:
                continue
            raise AssertionError("accepted missing or misattributed trace")


def inspect(path):
    pages, py, batches = [
        phases.read(path / name) for name in ("page.json", "python.json", "slices.json")
    ]
    cases = phases.lines(path / "cycles.jsonl")
    assert len(cases) == 48
    check_trace(batches, phases.read(path / "driver.json"))
    index = {(case, step, kind): stamp for case, step, kind, stamp, _ in py["steps"]}
    aligned = bounds(py, index, pages, cases)
    if batches:
        delta, width = clocks(batches, pages, aligned)
        print("offset", round(delta, 3), round(width, 3), sum(b["count"] for b in batches))
        slow_tasks(batches, delta, index, cases)
        bad = [dict(b) for b in batches]
        bad[1]["markers"] = batches[0]["markers"]
        try:
            clocks(bad, pages, aligned)
        except AssertionError:
            pass
        else:
            raise AssertionError("accepted stale batch")
    for changed in ([], pages[0]["changed"] * 2, [pages[0]["beats"][-1] + 500]):
        try:
            bounds(py, index, [dict(pages[0], changed=changed), *pages[1:]], cases)
        except (AssertionError, ValueError):
            continue
        raise AssertionError("accepted broken mutation evidence")
    groups = {}
    for i, (c, page, (shift, radius)) in enumerate(zip(cases, pages, aligned, strict=True)):
        if batches:
            batch = batches[i // 4]
            mark = batch["markers"][i % 4]
        if i == 0 and path.name == "tasksPilotWire":
            assert batches
            inp = page["actions"][0][1]
            assert any(a <= inp + 2 and a + d >= inp + 70 for a, d in page["long"])
            control = match(batch, mark, page, inp, inp + 75)
            assert control[0] >= 70 and control[2] is not None
            print("control", control)
        if c["i"] < 0 or c["fault"] != "ok":
            continue
        name = c["case"]
        (changed,) = page["changed"]
        (end,) = c["returned"]
        click = page["actions"][1][1]
        detection = end - changed - shift
        assert detection >= -radius
        groups.setdefault(c["mode"], []).append(
            (
                c["cycle"],
                changed - click,
                detection,
                radius,
                index[name, "s35", "step.end"] - end,
                page["fetch"][2] - click,
                changed - page["fetch"][2],
            )
        )
        ticks = page["beats"]
        tail = index[name, "s35", "step.end"] - end
        if max(detection, tail, changed - page["fetch"][2]) >= 100:
            print(
                "delay",
                name,
                *[
                    round(x, 2)
                    for x in (page["fetch"][2] - click, changed - click, detection, radius, tail)
                ],
            )
        for a, b in zip(ticks, ticks[1:]):
            if b - a < 300:
                continue
            detail = match(batch, mark, page, a, b) if batches else []
            print("pause", name, c["mode"], round(a, 2), round(b - a, 2), detail)
    assert sum(map(len, groups.values())) == 40
    print(
        "combined",
        path.name,
        *[stats(v) for v in zip(*(row for rows in groups.values() for row in rows), strict=True)],
    )
    for mode, group in groups.items():
        print(path.name, mode, len(group), *[stats(v) for v in zip(*group, strict=True)])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    for arg in sys.argv[1:]:
        inspect(Path(arg))
