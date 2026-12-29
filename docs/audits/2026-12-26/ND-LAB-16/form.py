"""Exercise repeated fieldsets through a browser submission and a separate read."""

import argparse
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from testence.api import ApiClient
from testence.dsl import Actions, StepFailed
from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.evidence import EvidenceWriter
from testence.fingerprints import FingerprintStore
from testence.loopback import LoopbackHTTPServer
from testence.oracle import ExpectedState, OracleFailed


def form(n, pos, fault):
    groups = []
    for i in range(n):
        title = "Чужая" if fault == "renamed" and i == pos else f"Позиция {i}"
        markup = f"""<fieldset data-line="{i}"><legend>{title}</legend>
        <label>Цена<input></label>
        <label>Единица продажи<input id="unit{i}" name="unit{i}" value="шт" required></label>
        <label>Категория расчёта<select><option>Еда</option></select></label>
        <label>Шаг<input type=number></label><label>Минимум<input type=number></label>
        <label>Правило<select><option>Фиксированное</option></select></label>
        <label>Количество<input type=number></label></fieldset>"""
        groups.append(markup)
        if fault == "duplicate" and i == pos:
            groups.append(markup)
    return (
        "<!doctype html><meta charset=utf-8><form>"
        + "".join(groups)
        + """<button>Сохранить</button></form>
        <p id="unit">Waiting</p><p id="result">Pending</p>
        <script>
        window.audit = [];
        const form=document.querySelector("form");
        form.oninput=e=>{
          audit.push([e.target.id,e.isTrusted]);
          document.querySelector("#unit").textContent=e.target.id+" "+e.target.value;
        };
        form.onclick=e=>{
          if(e.target.tagName==="BUTTON") audit.push(["click",e.isTrusted]);
        };
        form.onsubmit=async e=>{
          e.preventDefault();
          audit.push(["submit",e.isTrusted]);
          const res=await fetch(location.pathname,{method:"POST",
            body:JSON.stringify(Object.fromEntries(new FormData(form)))});
          const row=await res.json();
          document.querySelector("#result").textContent=row.receipt;
        };
        </script>"""
    ).encode()


@contextmanager
def site():
    cases = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, payload, kind="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):  # noqa: N802
            if self.path.startswith("/edit/"):
                return self.respond(cases[self.path[6:]]["html"], "text/html; charset=utf-8")
            if self.path.startswith("/read/"):
                record = cases[self.path[6:]]
                record["reads"].append(self.headers.get("Cache-Control"))
                return self.respond(json.dumps(record["stored"]).encode())
            self.send_error(404)

        def do_POST(self):  # noqa: N802
            assert self.path.startswith("/edit/")
            record = cases[self.path[6:]]
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            record["writes"].append(sent)
            stored = sent.copy()
            changed = [key for key, value in sent.items() if value != "шт"]
            assert len(changed) == 1
            key = changed[0]
            if record["fault"] == "neighbor":
                other = next(k for k in sent if k != key)
                stored[key], stored[other] = stored[other], stored[key]
            if record["fault"] != "lost":
                record["stored"] = stored
            receipt = "Сохранено " + key + " " + sent[key]
            if record["fault"] == "wrong-ui":
                receipt = "Ошибка"
            self.respond(json.dumps(dict(receipt=receipt)).encode())

    with LoopbackHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            yield cases, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def run(engine, writer, store, cases, url, n, i, arm, fault="ok"):
    case = f"{fault}-{n}-{i}-{arm}"
    assert case not in cases
    pos = (0, n // 2, n - 1)[i % 3]
    key = f"unit{pos}"
    seed = {f"unit{k}": "шт" for k in range(n)}
    value = f"порция {i + 1}"
    expected = {**seed, key: value}
    record = dict(html=form(n, pos, fault), stored=seed, writes=[], reads=[], fault=fault)
    cases[case] = record
    scope = f'fieldset[data-line="{pos}"]' if arm else "fieldset"
    owner = Target("css", scope + f':has(legend:text-is("Позиция {pos}"))')
    field = Target("label", "Единица продажи", within=owner)
    a = Actions(engine, writer, case, store)
    page = engine.native_page()
    stamps = [perf_counter_ns()]
    phase = "goto"
    with ApiClient(url) as api:
        try:
            a.goto(f"{url}/edit/{case}")
            stamps.append(perf_counter_ns())
            phase = "fill"
            a.fill(field, value)
            stamps.append(perf_counter_ns())
            phase = "updated"
            a.expect_text(
                Target("css", "#unit"), f"{key} {value}", claim_id="unit", assertion_id=phase
            )
            stamps.append(perf_counter_ns())
            phase = "click"
            a.click(Target("role", "button", name="Сохранить"))
            stamps.append(perf_counter_ns())
            phase = "saved"
            a.expect_text(
                Target("css", "#result"),
                f"Сохранено {key} {value}",
                claim_id="unit",
                assertion_id=phase,
            )
            stamps.append(perf_counter_ns())
            phase = "persisted"
            a.verify_state(
                "units",
                lambda: api.get_fresh(f"/read/{case}"),
                ExpectedState.fields("Все единицы сохранены", expected),
                deadline_ms=600,
                claim_id="unit",
                assertion_id=phase,
            )
            stamps.append(perf_counter_ns())
        except StepFailed as exc:
            assert fault in ("duplicate", "renamed", "wrong-ui"), (fault, phase, exc)
            assert phase == ("saved" if fault == "wrong-ui" else "fill")
            if fault == "duplicate":
                assert "strict mode violation" in str(exc)
            else:
                assert (
                    isinstance(exc.__cause__, AssertionError)
                    if fault == "wrong-ui"
                    else "Timeout" in str(exc)
                )
        except OracleFailed:
            assert phase == "persisted" and fault in ("lost", "neighbor")
        else:
            assert fault == "ok"
    trusted = page.evaluate("window.audit")
    if fault in ("duplicate", "renamed"):
        assert trusted == [] and not record["writes"] and not record["reads"]
    else:
        assert trusted == [[key, True], ["click", True], ["submit", True]]
        assert record["writes"] == [expected]
        assert all(v == "no-cache" for v in record["reads"])
        if fault == "wrong-ui":
            assert not record["reads"] and record["stored"] == expected
        elif fault == "ok":
            assert len(record["reads"]) == 1 and record["stored"] == expected
        else:
            assert record["reads"] and record["stored"] != expected
    del record["html"]
    if fault != "ok":
        return {}
    times = {
        name: (b - a) / 1e6
        for name, a, b in zip(
            ("goto", "fill", "updated", "click", "saved", "persisted"),
            stamps[:-1],
            stamps[1:],
            strict=True,
        )
    }
    return {
        **times,
        "cycle": (stamps[-1] - stamps[0]) / 1e6,
        "edit": (stamps[-1] - stamps[1]) / 1e6,
    }


def main(root, pairs, reverse):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root.mkdir(exist_ok=False)
    store = FingerprintStore(root / "memory.json", worker="")
    engine = PlaywrightCdpEngine(headed=False, debug_port=0, timeout_ms=1800)
    engine.defer_render_probe = True
    with (
        site() as (cases, url),
        EvidenceWriter(root, run_id="forms", worker="", project_id="synthetic") as writer,
    ):
        try:
            engine.start()
            for fault in ("duplicate", "renamed", "neighbor", "lost", "wrong-ui"):
                for arm in (0, 1):
                    run(engine, writer, store, cases, url, 3, 1, arm, fault)
                    print(fault, arm, "ok", flush=True)
            with (root / "pairs.jsonl").open("x", encoding="utf-8") as out:
                for n in (100, 2) if reverse else (2, 100):
                    data = []
                    for i in range(-1, pairs):
                        first = (i + reverse) % 2
                        arms = [None, None]
                        for arm in (first, 1 - first):
                            arms[arm] = run(engine, writer, store, cases, url, n, i, arm)
                        if i >= 0:
                            data.append(arms)
                            print(
                                json.dumps(dict(n=n, i=i, first=first, arms=arms)),
                                file=out,
                                flush=True,
                            )
                    for key in ("fill", "edit", "cycle"):
                        print(
                            n,
                            key,
                            *(round(median(r[arm][key] for r in data), 2) for arm in (0, 1)),
                            flush=True,
                        )
        finally:
            engine.stop()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--pairs", type=int, default=18)
    p.add_argument("--reverse", action="store_true")
    args = p.parse_args()
    main(args.out, args.pairs, args.reverse)
