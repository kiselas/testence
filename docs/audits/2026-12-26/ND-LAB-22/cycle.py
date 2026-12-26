"""Interleave source attribution implementations on a real single-worker UI save."""

import ast
import json
import sys
from itertools import groupby
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns
from unittest.mock import patch

from testence import oracle
from testence.engine import Target
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-16"))
import form  # noqa: E402
from report import lines  # noqa: E402

COUNT = 30
EXTRA = b"""<script>
for(let i=0;i<30;i++){
    const slot=document.createElement("div");
    slot.id="preview"+i;
    slot.textContent="Pending";
    document.body.appendChild(slot);
    form.addEventListener("input",e=>slot.textContent=i+" "+e.target.value);
}
</script>"""


def run(context, direction, i, arm, fault):
    engine, writer, store, cases, url, n = context
    case = f"{fault}-{direction}-{i}-{arm}"
    key = f"unit{i % n}"
    value = f"box {direction} {i + 1} {fault}"
    seed = {f"unit{k}": "шт" for k in range(n)}
    expected = {**seed, key: value}
    assert case not in cases
    record = cases[case] = dict(
        html=form.form(n, i % n, fault) + EXTRA, stored=seed, writes=[], reads=[], fault=fault
    )
    field = Target(
        "label", "Единица продажи", within=Target("css", f'fieldset[data-line="{i % n}"]')
    )
    actions = form.Actions(engine, writer, case, store)
    start = perf_counter_ns()
    with form.ApiClient(url) as api:
        actions.goto(url + "/edit/" + case)
        actions.fill(field, value)
        actions.expect_text(
            Target("css", "#unit"), key + " " + value, claim_id="unit", assertion_id="updated"
        )
        begin = perf_counter_ns()
        for index in range(COUNT):
            actions.expect_text(
                Target("css", f"#preview{index}"),
                f"{index} {value}",
                claim_id="unit",
                assertion_id=f"preview.{index}",
            )
        end = perf_counter_ns()
        actions.click(Target("role", "button", name="Сохранить"))
        try:
            actions.expect_text(
                Target("css", "#result"),
                f"Сохранено {key} {value}",
                claim_id="unit",
                assertion_id="saved",
            )
        except form.StepFailed as exc:
            assert fault == "wrong-ui" and isinstance(exc.__cause__, AssertionError)
        else:
            assert fault != "wrong-ui"
            try:
                actions.verify_state(
                    "units",
                    lambda: api.get_fresh("/read/" + case),
                    oracle.ExpectedState.fields("all units", expected),
                    deadline_ms=0,
                    claim_id="unit",
                    assertion_id="persisted",
                )
            except oracle.OracleFailed:
                assert fault == "neighbor"
            else:
                assert fault == "ok"
        finish = perf_counter_ns()
    assert engine.native_page().evaluate("window.audit") == [
        [key, True],
        ["click", True],
        ["submit", True],
    ]
    assert record["writes"] == [expected] and (record["stored"] == expected) == (
        fault != "neighbor"
    )
    assert record["reads"] == ([] if fault == "wrong-ui" else ["no-cache"])
    return dict(
        case=case,
        n=n,
        direction=direction,
        i=i,
        arm=arm,
        fault=fault,
        key=key,
        checks=(end - begin) / 1e6,
        cycle=(finish - start) / 1e6,
    )


def callers():
    # Build an independent file:line oracle, even after formatting or moving this file.
    path = Path(__file__).resolve()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = next(f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "run")
    numbers = sorted(
        node.lineno
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"expect_text", "verify_state"}
    )
    assert len(set(numbers)) == len(numbers) == 4
    return [f"{path.relative_to(Path.cwd().resolve()).as_posix()}:{n}" for n in numbers]


def verify(path, rows):
    updated, preview, saved, persisted = callers()
    log = lines(path / "source/run.jsonl")
    total = 0
    for row, (case, group) in zip(rows, groupby(log, key=lambda r: r["test"]), strict=True):
        assert case == row["case"]
        events = list(group)
        wrong = row["fault"] == "wrong-ui"
        lost = row["fault"] == "neighbor"
        steps = [e for e in events if e["kind"] == "step.end"]
        assert [
            (e["step"], e["kind"]) for e in events if e["kind"] in ("step.start", "step.end")
        ] == [(f"s{i}", kind) for i in range(1, COUNT + 6) for kind in ("step.start", "step.end")]
        assert [(e.get("operation") or {}).get("method") for e in steps] == [None, "fill"] + [
            "expect_text"
        ] * (COUNT + 1) + ["click", "expect_text"]
        assert steps[1]["fingerprint"]["id"] == row["key"]
        assert [e["status"] for e in steps] == ["ok"] * (COUNT + 4) + ["fail" if wrong else "ok"]
        assert all(
            not e.get("weakenings") and e["operation"]["dispatch"] == "returned"
            for e in steps[1:]
            if e["status"] == "ok"
        )
        wanted = [("updated", "ui", "passed", "s3", updated)]
        wanted.extend((f"preview.{i}", "ui", "passed", f"s{i + 4}", preview) for i in range(COUNT))
        wanted.append(("saved", "ui", "failed" if wrong else "passed", f"s{COUNT + 5}", saved))
        if not wrong:
            wanted.append(("persisted", "api", "failed" if lost else "passed", None, persisted))
        actual = [e for e in events if e["kind"] == "assertion"]
        assert all(e["claim_id"] == "unit" for e in actual)
        for e, want in zip(actual, wanted, strict=True):
            got = (e["assertion_id"], e["oracle_kind"], e["outcome"], e.get("step"), e["source"])
            assert got == want, (case, got, want)
        total += len(actual)
    assert total == len(rows) * (COUNT + 3) - 2
    print("verified", len(rows), "cycles", total, "assertion sources", callers())


def report(rows):
    for direction in (0, 1, None):
        batch = [
            r
            for r in rows
            if (direction is None or r["direction"] == direction)
            and r["i"] >= 0
            and r["fault"] == "ok"
        ]
        for key in ("checks", "cycle"):
            a, b = [[r[key] for r in batch if r["arm"] == arm] for arm in (0, 1)]
            assert len(a) == len(b) == (20 if direction is None else 10)
            print(
                direction,
                key,
                "p50/p95/total",
                [
                    [
                        round(t, 2)
                        for t in (median(v), quantiles(v, n=20, method="inclusive")[-1], sum(v))
                    ]
                    for v in (a, b)
                ],
                "delta %",
                round(100 * (sum(b) / sum(a) - 1), 2),
                "faster",
                sum(y < x for x, y in zip(a, b, strict=True)),
            )


def schedule(balanced):
    if balanced:
        # Keep the second warm-up out of the measured block. Its two positions
        # would shift every subsequent pair relative to a four-save cadence.
        yield 0, -1, 1
        yield 1, -1, 0
        for direction in (0, 1):
            for i in range(10):
                yield direction, i, (i + i // 2 + direction) % 2
    else:
        for direction in (0, 1):
            for i in range(-1, 10):
                yield direction, i, (i + direction) % 2


def measure(path, baseline, n, *, balanced=False):
    path.mkdir(exist_ok=False)
    functions = (baseline._source_location, oracle._source_location)
    engine = form.PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    engine.defer_render_probe = True
    store = FingerprintStore(path / "memory.json", worker="")
    with (
        form.site() as (cases, url),
        EvidenceWriter(path, run_id="source", worker="", project_id="synthetic") as writer,
        (path / "cycles.jsonl").open("x", encoding="utf-8") as out,
    ):
        context = (engine, writer, store, cases, url, n)
        try:
            engine.start()
            for direction, i, first in schedule(balanced):
                for arm in (first, 1 - first):
                    with patch.object(oracle, "_source_location", functions[arm]):
                        result = run(context, direction, i, arm, "ok")
                    print(json.dumps(result), file=out, flush=True)
            for fault in ("wrong-ui", "neighbor"):
                for arm, fn in enumerate(functions):
                    with patch.object(oracle, "_source_location", fn):
                        result = run(context, 0, 1, arm, fault)
                    print(json.dumps(result), file=out, flush=True)
        finally:
            engine.stop()
    rows = lines(path / "cycles.jsonl")
    assert len(rows) == 48
    verify(path, rows)
    report(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    import baseline

    n = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    assert n in (2, 100)
    assert sys.argv[4:] in ([], ["--balanced"])
    measure(Path(sys.argv[2]).resolve(), baseline, n, balanced=bool(sys.argv[4:]))
