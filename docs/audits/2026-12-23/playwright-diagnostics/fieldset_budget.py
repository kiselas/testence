"""Bound the affected NextDish work and time the analogous selector on synthetic fieldsets."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from row_scope import CLOCK, READS, Engine, parts

from testence.dsl import Actions
from testence.engine import Target, outcome_snapshot
from testence.evidence import EvidenceWriter, read_serial_ledger
from testence.fingerprints import FingerprintStore


def budget(suite, z, tag):
    prefix = f"s8295-ch{tag}"
    name = prefix + "-pairedcss"
    events = list(read_serial_ledger(suite / "runs" / name))
    costs = json.loads((z / prefix / name / "fingerprints-cost.json").read_bytes())["rows"]
    totals = Counter()
    begins = {(e["proof_id"], e["step"]): e for e in events if e["kind"] == "step.start"}
    ends = [e for e in events if e["kind"] == "step.end" and e["status"] == "ok"]
    for end, cost in zip(ends, costs, strict=True):
        assert end["seq"] == cost["seq"]
        start = begins[end["proof_id"], end["step"]]
        method = (start.get("operation") or {}).get("method")
        if method not in ("fill", "click"):
            continue
        totals["actions"] += 1
        target = start["target"]
        if (
            not target.startswith(("role=", "label="))
            or " within=(css='" not in target
            or not target.endswith("')")
        ):
            continue
        match = outcome_snapshot._LIST.fullmatch(target.split(" within=(css='", 1)[1][:-2])
        if not match or match[3]:
            continue
        assert match[1] == "fieldset" and match[2].startswith("legend:text-is(")
        assert method == "fill" and cost["selector"] == "label" and cost["scoped"]
        assert end["children"] == 0 and end["operation"]["dispatch"] == "returned"
        totals["matching"] += 1
        totals["step_ms"] += end["duration_ms"]
        totals["diagnostic_ms"] += cost["read"] / 1e6
    assert totals["matching"] == 161 and totals["actions"] == 949
    run_ms = events[-1]["duration_ms"]
    print(
        tag,
        dict(totals),
        "all %",
        100 * totals["step_ms"] / run_ms,
        "excluding diagnostic %",
        100 * (totals["step_ms"] - totals["diagnostic_ms"]) / run_ms,
    )


def form(size):
    return (
        "<!doctype html><meta charset=utf-8>"
        + "".join(
            f"""<fieldset><legend>Позиция {i}</legend>
        <label>Цена<input></label>
        <label>Единица продажи<input id="unit{i}" maxlength="60" required></label>
        <label>Категория расчёта<select><option>Еда</option></select></label>
        <label>Шаг<input type=number></label><label>Минимум<input type=number></label>
        <label>Правило<select><option>Фиксированное</option></select></label>
        <label>Количество<input type=number></label></fieldset>"""
            for i in range(size)
        )
        + """<p id="status">Waiting</p><script>
    window.observed=[];
    document.oninput=e=>{
        observed.push([e.target.id,e.isTrusted]);
        document.querySelector('#status').textContent=e.target.id+' '+e.target.value;
    };
    </script>"""
    )


def measure(engine, w, store, n, i, arm, html):
    page = engine._require_page()
    page.set_content(html)
    pos = (i + 1) % n
    owner = Target("css", f'fieldset:has(legend:text-is("Позиция {pos}"))')
    field = Target("label", "Единица продажи", within=owner)
    page.locator(f"#unit{pos}").scroll_into_view_if_needed()
    engine.optimized = bool(arm)
    clocks = parts(engine, field, arm)
    name = f"{n}-{i}-{arm}"
    a = Actions(engine, w, name, store)
    engine.redirects = 0
    start = perf_counter_ns()
    a.fill(field, "порция", intent="Unit")
    end = perf_counter_ns()
    a.expect_text(
        Target("css", "#status"), f"unit{pos} порция", claim_id="unit", assertion_id="updated"
    )
    assert engine.redirects == arm
    assert page.evaluate("window.observed") == [[f"unit{pos}", True]]
    assert store.get(name, "Unit")["id"] == f"unit{pos}"
    return [(clocks["parent_ms"] + clocks["child_ms"]) / READS, (end - start) / 1e6]


def sample(folder):
    folder.mkdir()
    engine = Engine(
        headed=False, debug_port=0, browser_channel="chromium-headless-shell", timeout_ms=2500
    )
    store = FingerprintStore(folder / "memory.json", worker="")
    samples = {}
    try:
        engine.start()
        engine._pw.selectors.register("row_clock", CLOCK, content_script=True)
        with EvidenceWriter(folder, run_id="steps", worker="", project_id="synthetic") as w:
            for n in (2, 10, 100, 500):
                html = form(n)
                pairs = []
                for i in range(-1, 20):
                    order = i % 2, 1 - i % 2
                    pair = {arm: measure(engine, w, store, n, i, arm, html) for arm in order}
                    if i >= 0:
                        pairs.append((pair[0], pair[1]))
                samples[n] = pairs
                for idx in (0, 1):
                    a, b = zip(*((a[idx], b[idx]) for a, b in pairs), strict=True)
                    print(
                        n,
                        ("selector", "fill")[idx],
                        "medians",
                        round(median(a), 3),
                        round(median(b), 3),
                        "aggregate %",
                        round(100 * (1 - sum(b) / sum(a)), 2),
                        "wins",
                        sum(x > y for x, y in zip(a, b, strict=True)),
                    )
    finally:
        engine.stop()
    events = [json.loads(line) for line in (folder / "steps/run.jsonl").read_bytes().splitlines()]
    assertions = [e for e in events if e["kind"] == "assertion"]
    assert len({e["test"] for e in assertions}) == len(assertions) == 168
    assert all(
        (e["claim_id"], e["assertion_id"], e["outcome"]) == ("unit", "updated", "passed")
        for e in assertions
    )
    (folder / "samples.json").write_text(json.dumps(samples), encoding="utf-8")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    suite, z = map(Path, sys.argv[1:3])
    for tag in "nopq":
        budget(suite, z, tag)
    if len(sys.argv) > 3:
        sample(z / sys.argv[3])
