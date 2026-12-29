"""Compare binding costs with a UI save, visible receipt and independent fresh GET."""

import json
import sys
from itertools import groupby
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from testence import oracle
from testence.engine import Target
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ND-LAB-16"))
import form  # noqa: E402
from report import lines  # noqa: E402


def run(context, mod, case, n, i, fault):
    engine, writer, store, cases, url = context
    pos = (0, n // 2, n - 1)[i % 3]
    key = f"unit{pos}"
    seed = {f"unit{k}": "шт" for k in range(n)}
    value = f"порция {i + 1}"
    expected = {**seed, key: value}
    html = form.form(n, pos, fault).replace(
        b'method:"POST",', b'method:"POST",headers:{"Content-Type":"application/json"},'
    )
    if fault == "ambiguous":
        # Insert a second value before the real one. The fixture accepts the last one.
        token = b"JSON.stringify(Object.fromEntries(new FormData(form)))"
        assert html.count(token) == 1
        html = html.replace(token, token + b""".replace('{','{"unit0":"other",')""")
    record = cases[case] = dict(html=html, stored=seed, writes=[], reads=[], fault=fault)
    owner = Target("css", f'fieldset:has(legend:text-is("Позиция {pos}"))')
    field = Target("label", "Единица продажи", within=owner)
    a = form.Actions(engine, writer, case, store)
    path = f"/edit/{case}"
    req = mod.RequestExpectation(
        path, "POST", origin=url, correlation_id=value if fault == "ambiguous" else None
    )
    state = mod.ExpectedState.fields("all units", expected)
    start = perf_counter_ns()
    with form.ApiClient(url) as api:
        a.goto(url + path)
        a.fill(field, value)
        a.expect_text(
            Target("css", "#unit"), f"{key} {value}", claim_id="unit", assertion_id="updated"
        )
        click = perf_counter_ns()
        try:
            mod.save_and_verify_state(
                a,
                Target("role", "button", name="Сохранить"),
                name="units",
                request=req,
                read=lambda: api.get_fresh(f"/read/{case}"),
                expected=state,
                deadline_ms=0,
                claim_id="unit",
                assertion_id="persisted",
            )
        except mod.OracleFailed:
            assert fault in ("lost", "neighbor")
        except mod.OracleInconclusive as exc:
            assert fault == "ambiguous" and "ambiguous JSON" in str(exc)
        else:
            assert fault in ("ok", "wrong-ui")
        response = perf_counter_ns()
        try:
            a.expect_text(
                Target("css", "#result"),
                f"Сохранено {key} {value}",
                claim_id="unit",
                assertion_id="saved",
            )
        except form.StepFailed as exc:
            assert fault == "wrong-ui" and isinstance(exc.__cause__, AssertionError)
        else:
            assert fault != "wrong-ui"
        end = perf_counter_ns()
    assert engine.native_page().evaluate("window.audit") == [
        [key, True],
        ["click", True],
        ["submit", True],
    ]
    assert record["writes"] == [expected]
    assert (record["stored"] == expected) == (fault not in ("lost", "neighbor"))
    assert record["reads"] == ([] if fault == "ambiguous" else ["no-cache"])
    assert engine.network_limit_hits() == 0
    return dict(
        case=case,
        n=n,
        i=i,
        key=key,
        fault=fault,
        save=(response - click) / 1e6,
        cycle=(end - start) / 1e6,
    )


def verify(log, rows):
    for result, (case, group) in zip(rows, groupby(log, key=lambda e: e["test"]), strict=True):
        assert result["case"] == case
        events = list(group)
        fault = result["fault"]
        assert [
            (e["step"], e["kind"]) for e in events if e["kind"] in ("step.start", "step.end")
        ] == [(f"s{i}", kind) for i in range(1, 6) for kind in ("step.start", "step.end")]
        steps = [e for e in events if e["kind"] == "step.end"]
        assert [e["step"] for e in steps] == ["s1", "s2", "s3", "s4", "s5"]
        assert [(e.get("operation") or {}).get("method") for e in steps] == [
            None,
            "fill",
            "expect_text",
            "click",
            "expect_text",
        ]
        assert steps[1]["fingerprint"]["id"] == result["key"]
        assert all(
            not e.get("weakenings") and e["operation"]["dispatch"] == "returned"
            for e in steps[1:]
            if e["status"] == "ok"
        )
        assert [e["status"] for e in steps] == ["ok"] * 4 + [
            "fail" if fault == "wrong-ui" else "ok"
        ]
        state = {"lost": "failed", "neighbor": "failed", "ambiguous": "inconclusive"}.get(
            fault, "passed"
        )
        assert [
            (e["claim_id"], e["assertion_id"], e["oracle_kind"], e["outcome"], e.get("step"))
            for e in events
            if e["kind"] == "assertion"
        ] == [
            ("unit", "updated", "ui", "passed", "s3"),
            ("unit", "persisted", "api", state, None),
            ("unit", "saved", "ui", "failed" if fault == "wrong-ui" else "passed", "s5"),
        ]
        [proof] = [e for e in events if e["kind"] == "oracle"]
        assert proof["ok"] == (state == "passed")
        assert proof["observation"]["outcome"] == state and proof["observation"]["attempts"] == int(
            fault != "ambiguous"
        )
        assert proof["operation"]["matching_requests"] == int(fault != "ambiguous")
        assert proof["operation"].get("ambiguous_requests", 0) == int(fault == "ambiguous")


def measure(path, baseline, reverse):
    path.mkdir(exist_ok=False)
    store = FingerprintStore(path / "memory.json", worker="")
    engine = form.PlaywrightCdpEngine(
        headed=False,
        debug_port=0,
        timeout_ms=1800,
        api_prefix="/edit/",
        capture_network_bodies=True,
    )
    engine.defer_render_probe = True
    with (
        form.site() as (cases, url),
        EvidenceWriter(path, run_id="binding", worker="", project_id="synthetic") as writer,
        (path / "cycles.jsonl").open("x", encoding="utf-8") as out,
    ):
        context = (engine, writer, store, cases, url)
        try:
            engine.start()
            for n in (100, 2) if reverse else (2, 100):
                for i in range(-1, 12):
                    first = (i + i // 2 + reverse) % 2
                    for arm in (first, 1 - first):
                        row = run(context, (baseline, oracle)[arm], f"ok-{n}-{i}-{arm}", n, i, "ok")
                        print(json.dumps(dict(**row, arm=arm)), file=out, flush=True)
            for fault in ("lost", "neighbor", "wrong-ui", "ambiguous"):
                print(json.dumps(run(context, oracle, fault, 3, 1, fault)), file=out, flush=True)
        finally:
            engine.stop()
    rows = lines(path / "cycles.jsonl")
    assert len(rows) == 56
    verify(lines(path / "binding/run.jsonl"), rows)
    for n in (2, 100):
        for arm in (0, 1):
            batch = [r for r in rows if r["n"] == n and r["i"] >= 0 and r["arm"] == arm]
            assert len(batch) == 12
            times = [r["cycle"] for r in batch]
            print(
                n,
                arm,
                "p50/p95/total",
                *[
                    round(v, 2)
                    for v in (
                        median(times),
                        quantiles(times, n=20, method="inclusive")[-1],
                        sum(times),
                    )
                ],
                "save>=500",
                sum(r["save"] >= 500 for r in batch),
            )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    import baseline

    assert sys.argv[2] in ("A", "B")
    measure(root / sys.argv[2], baseline, sys.argv[2] == "B")
