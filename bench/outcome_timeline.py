"""Opt-in instrumentation for the synthetic invoice benchmark, never an oracle."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from statistics import median

# A renderer clock reading is bracketed by two host monotonic samples.
# Allow one millisecond on both sides for the browser clock's resolution.
RESOLUTION_MS = 1.0
SPIKE_MS = 400

CALIBRATE = """import json, time

def tick():
    return time.monotonic_ns()/1e6

def bracket(page):
    return [[tick(),page.evaluate("() => performance.now()"),tick()] for _ in range(3)]

"""

COLLECT = """
        del ex.engine.visible_outcomes, ex.engine._wait_for_node
        browser = page.evaluate("() => window.measurements")
        clocks += bracket(page)
        Path(f"timeline-{number}.json").write_text(json.dumps(dict(
            number=number,worker=os.environ["PYTEST_XDIST_WORKER"],clocks=clocks,
            browser=browser,host=host,phases=phases)))
"""


def instrument(form, test, controls):
    """Read page timing once, after all UI and persistence checks are complete."""

    def insert(source, anchor, extra):
        if source.count(anchor) != 1:
            raise ValueError(f"instrumentation anchor changed: {anchor}")
        return source.replace(anchor, anchor + extra)

    form = insert(form, "<script>", "\nwindow.measurements = [];")
    form = insert(
        form,
        "if (!event.isTrusted) return;",
        """
    const mark = {dispatch: performance.now()};
    window.measurements.push(mark);""",
    )
    form = insert(
        form,
        "const i = data.revision;",
        """
    mark.received = performance.now();
    mark.revision = i;
    mark.delay = data.delay;""",
    )
    if controls:
        # Simulate one blocked renderer after its normal timer. Never run this
        # on a real site or inside the replay engine.
        form = insert(
            form,
            "const update = () => {",
            """
        if (NUMBER === 0 && i === 4) {
            const end = performance.now() + 600;
            while (performance.now() < end) {}
        }""",
        )
    form = insert(
        form,
        'fields[2].textContent = "total " + (i*12);',
        """
        mark.dom = performance.now();
        requestAnimationFrame(() => { mark.frame = performance.now(); });""",
    )
    test = CALIBRATE + test
    test = insert(
        test,
        'ex.goto(f"/form/{number}")',
        """
        page=ex.engine._require_page()
        clocks=bracket(page)
        host=[]
        phases=[]
        active=None
        read=ex.engine._wait_for_node
        scan=ex.engine.visible_outcomes
        def timed_read(*args,**kwargs):
            if active is not None:
                active["calls"]+=1
            result=read(*args,**kwargs)
            if active is not None:
                active["signals"].append(tick())
            return result
        def timed_scan(targets, **kwargs):
            if active is None:
                return scan(targets, **kwargs)
            start=tick()
            result=scan(targets, **kwargs)
            active["scans"].append([start,tick()])
            return result
        ex.engine._wait_for_node=timed_read
        ex.engine.visible_outcomes=timed_scan""",
    )
    test = insert(
        test,
        'ex.fill(Target("role","textbox",name="Order"),order)',
        """
            before=tick()""",
    )
    test = insert(
        test,
        'with ex.expect_outcome(outcomes,expected="ok",timeout_ms=6500):',
        """
                click=tick()""",
    )
    test = insert(
        test,
        'ex.click(Target("role","button",name="Save"))',
        """
                returned=tick()
                active=dict(revision=i,calls=0,signals=[],scans=[])
            host.append([i,before,click,returned,tick()])
            phases.append(active)
            active=None""",
    )
    test = insert(test, 'assertion_id=f"a.stored.{i}",claim_id=f"stored.{i}")', COLLECT)
    return form, test


def ordered(*values):
    if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in values):
        raise ValueError("invalid timeline timestamp")
    if any(a > b for a, b in zip(values, values[1:])):
        raise ValueError("timeline clock reversed")


def offset(clocks):
    """Bound host minus renderer milliseconds without assuming symmetric latency."""
    if len(clocks) != 6:
        raise ValueError("missing clock probes")
    previous = last_browser = 0
    bounds = []
    for start, browser, end in clocks:
        ordered(previous, start, end)
        ordered(last_browser, browser)
        bounds.append((start - browser - RESOLUTION_MS, end - browser + RESOLUTION_MS))
        previous, last_browser = end, browser
    low = max(b[0] for b in bounds)
    high = min(b[1] for b in bounds)
    if low > high:
        raise ValueError("inconsistent clock probes")
    return low, high


def constrain(host, browser, server, bounds, delay, phases=None):
    i, before, click, returned, observed = host
    if browser["revision"] != i or server["revision"] != i or browser["delay"] != delay:
        raise ValueError("wrong revision or planned delay")
    ordered(before, click, returned, observed)
    if phases is not None:
        if (
            type(phases.get("revision")) is not int
            or phases["revision"] != i
            or type(phases.get("calls")) is not int
            or phases["calls"] < 1
            or not isinstance(phases.get("signals"), list)
            or len(phases["signals"]) != 1
            or not isinstance(phases.get("scans"), list)
            or len(phases["scans"]) != 1
            or not isinstance(phases["scans"][0], list)
            or len(phases["scans"][0]) != 2
        ):
            raise ValueError("expected one stable signal and one strict outcome scan")
        start, end = phases["scans"][0]
        ordered(returned, phases["signals"][0], start, end, observed)
    dispatch, received, dom = (browser[k] for k in ("dispatch", "received", "dom"))
    ordered(dispatch, received, dom)
    entered, synced, released, acquired, sending, sent = (
        server[k] for k in ("entered", "synced", "released", "acquired", "sending", "sent")
    )
    # Browser JSON parsing can finish before the handler returns from write().
    ordered(click, entered, synced, released, acquired, sending, sent)
    ordered(sending, observed)
    lo, hi = bounds
    # Narrow the offset with causal constraints only. Do not assign the return
    # path or a late DOM update to Playwright when the clocks can't resolve it.
    lo = max(lo, click - dispatch, sending - received)
    hi = min(hi, entered - dispatch, returned - dispatch, observed - dom)
    if phases is not None:
        hi = min(hi, phases["signals"][0] - dom)
    if lo > hi:
        raise ValueError("inconsistent cross-clock timestamps")
    return lo, hi


def revision(host, browser, server, bounds, delay, phases=None):
    i, before, click, returned, observed = host
    dispatch, received, dom = (browser[k] for k in ("dispatch", "received", "dom"))
    entered, synced, released, acquired, sending, sent = (
        server[k] for k in ("entered", "synced", "released", "acquired", "sending", "sent")
    )
    lo, hi = bounds
    row = dict(
        revision=i,
        delay_ms=delay,
        uncertainty_ms=hi - lo,
        before_ms=click - before,
        click_ms=returned - click,
        to_dispatch_ms=[dispatch + lo - click, dispatch + hi - click],
        return_ms=[returned - dispatch - hi, returned - dispatch - lo],
        wait_ms=observed - returned,
        handler_ms=sending - entered,
        sync_ms=synced - entered,
        hold_ms=released - synced,
        lock_ms=acquired - released,
        service_ms=sending - acquired,
        send_ms=sent - sending,
        ui_ms=dom - received,
        ui_extra_ms=dom - received - delay,
        ingress_ms=[entered - dispatch - hi, entered - dispatch - lo],
        response_ms=[received + lo - sending, received + hi - sending],
        detection_ms=[observed - max(returned, dom + hi), observed - max(returned, dom + lo)],
    )
    if phases is not None:
        signal = phases["signals"][0]
        start, end = phases["scans"][0]
        row.update(
            probe_calls=phases["calls"],
            signal_ms=[signal - max(returned, dom + hi), signal - max(returned, dom + lo)],
            to_scan_ms=start - signal,
            scan_ms=end - start,
            after_scan_ms=observed - end,
        )
    if "frame" in browser:
        ordered(dom, browser["frame"])
        row["frame_ms"] = browser["frame"] - dom
    # Conservative common-clock intervals. A click may overlap the handler.
    # These are diagnostic dimensions, never add them as saved wall time.
    spans = {
        "before": (before, click),
        "click": (click, returned),
        "ingress": (dispatch + hi, entered),
        "sync": (entered, synced),
        "backend": (synced, sending),
        "lock": (released, acquired),
        "response": (sending, received + lo),
        "expected_ui": (received + hi, min(received + delay, dom) + lo),
        "extra_ui": (received + delay + hi, dom + lo),
        "detection": (max(returned, dom + hi), observed),
    }
    return row, spans


def windows(spans):
    """Sweep half-open intervals. Never count two phases of one worker twice."""
    changes = defaultdict(list)
    for idx, span in enumerate(spans):
        start, end = span["start"], span["end"]
        ordered(start, end)
        if end - start >= SPIKE_MS:
            changes[start].append((idx, True))
            changes[end].append((idx, False))
    active = set()
    last = None
    shared = []
    for now in sorted(changes):
        workers = {spans[j]["worker"] for j in active}
        if len(workers) > 1:
            shared.append(dict(start=last, ms=now - last, workers=len(workers), ids=sorted(active)))
        for j, adding in changes[now]:
            if adding:
                active.add(j)
            else:
                active.remove(j)
        last = now
    return shared


def analyze(pages, posts, workers, steps, pattern, *, require_phases=False):
    if not pages or not pattern or steps < 1:
        raise ValueError("empty timeline")
    index = {}
    for post in posts:
        key = post["number"], post["revision"]
        if key in index:
            raise ValueError("duplicate POST")
        index[key] = post
    if len(pages) != len(workers) or set(workers) != set(range(len(workers))):
        raise ValueError("missing variants")
    rows = []
    spikes = []
    split = require_phases or any("phases" in page for page in pages)
    for number, page in enumerate(pages):
        if page["number"] != number or page["worker"] != workers[number]:
            raise ValueError("case or worker mismatch")
        if len(page["host"]) != steps or len(page["browser"]) != steps:
            raise ValueError("missing or duplicate timing records")
        if split and (
            not isinstance(page.get("phases"), list)
            or len(page["phases"]) != steps
            or not all(isinstance(p, dict) for p in page["phases"])
        ):
            raise ValueError("missing or duplicate outcome phases")
        bounds = offset(page["clocks"])
        revisions = []
        previous = page["clocks"][2][2]
        for i, (host, browser) in enumerate(zip(page["host"], page["browser"]), 1):
            if host[0] != i or (number, i) not in index:
                raise ValueError("missing or unordered revision")
            ordered(previous, host[1], host[-1], page["clocks"][3][0])
            previous = host[-1]
            post = index.pop((number, i))
            delay = pattern[(number + i - 1) % len(pattern)]
            phase = page["phases"][i - 1] if split else None
            bounds = constrain(host, browser, post, bounds, delay, phase)
            revisions.append((host, browser, post, delay, phase))
        # A single page has a single time origin. Require the complete
        # sequence of revisions to agree on a common offset interval.
        for host, browser, post, delay, phase in revisions:
            row, spans = revision(host, browser, post, bounds, delay, phase)
            row.update(number=number, worker=workers[number])
            rows.append(row)
            for phase, (start, end) in spans.items():
                if end - start >= SPIKE_MS:
                    spikes.append(
                        dict(
                            number=number,
                            revision=row["revision"],
                            worker=workers[number],
                            phase=phase,
                            start=start,
                            end=end,
                        )
                    )
    if index:
        raise ValueError("unmatched POST")
    # Keep configured timer time and barrier alignment out of unexpected stalls.
    spikes.sort(key=lambda s: s["start"])
    expected = [s for s in spikes if s["phase"] == "expected_ui"]
    stalls = [s for s in spikes if s["phase"] not in ("expected_ui", "sync")]
    summary = {}
    for key in sorted(set(rows[0]) | {"frame_ms"}):
        if not key.endswith("_ms"):
            continue
        values = [r[key] for r in rows if key in r]
        if values and isinstance(values[0], list):
            for j, label in enumerate(("lower", "upper")):
                summary[key + "_" + label] = stats([v[j] for v in values])
        elif values:
            summary[key] = stats(values)
    return dict(
        observations=len(rows),
        summary=summary,
        rows=rows,
        missing_frames=sum("frame_ms" not in r for r in rows),
        expected=expected,
        expected_windows=windows(expected),
        stalls=stalls,
        shared_windows=windows(stalls),
    )


def stats(values):
    return dict(
        n=len(values),
        p50=round(median(values), 3),
        p95=round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 3),
        maximum=round(max(values), 3),
    )


def check_controls(result):
    by_id = {(r["number"], r["revision"]): r for r in result["rows"]}
    injected = {(0, 2), (1, 2), (2, 2), (0, 3)}
    actual = {k for k, r in by_id.items() if r["hold_ms"] >= SPIKE_MS}
    if injected != actual or by_id[0, 4]["ui_extra_ms"] < SPIKE_MS:
        raise ValueError("missing server or renderer control")
    stalls = result["stalls"]
    if not {(s["number"], s["revision"]) for s in stalls if s["phase"] == "backend"} >= injected:
        raise ValueError("missing measured backend stall")
    if not any(
        s["phase"] == "extra_ui" and s["number"] == 0 and s["revision"] == 4 for s in stalls
    ):
        raise ValueError("missing measured renderer stall")
    if not any(
        {
            (stalls[i]["number"], stalls[i]["revision"])
            for i in w["ids"]
            if stalls[i]["phase"] == "backend"
        }
        >= {(0, 2), (1, 2), (2, 2)}
        and w["workers"] >= 3
        for w in result["shared_windows"]
    ):
        raise ValueError("three handlers did not overlap")
    if not any(w["workers"] >= 3 for w in result["expected_windows"]):
        raise ValueError("no concurrent expected UI delays")


def collect(root, posts, workers, steps, pattern, controls):
    pages = [json.loads((root / f"timeline-{n}.json").read_text()) for n in range(len(workers))]
    report = analyze(pages, posts, workers, steps, pattern, require_phases=True)
    if controls:
        check_controls(report)
    return report
