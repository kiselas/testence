"""Exercise the same trusted Save path with independent server and page delays."""

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB75 = HERE.parent / "ND-LAB-75"
sys.path.insert(0, str(LAB75))
import run  # noqa: E402

DELAYS = ((0, 0), (40, 0), (0, 40), (70, 0), (0, 70), (45, 45), (100, 45), (130, 120))


def prepare(bench, mode):
    run.folder = folder
    run.name = name
    run.prepare(bench, mode)
    original = bench.TargetApp.do_POST
    measured = {}

    def receive(handler):
        if handler.path == "/save":
            n = int(handler.headers["X-Lab-Number"])
            delay, _ = DELAYS[n % len(DELAYS)]
            start = time.perf_counter_ns()
            if delay:
                time.sleep(delay / 1000)
            assert n not in measured
            measured[n] = (time.perf_counter_ns() - start) / 1e6
        return original(handler)

    bench.TargetApp.do_POST = receive
    anchor = 'const response=await fetch("/save",{method:"POST",body:value});'
    assert bench.FORM.count(anchor) == 1
    bench.FORM = bench.FORM.replace(
        anchor,
        """
        const n = Number(value.slice(6));
        const [server,paint] = DELAYS[n % DELAYS.length];
        const stamps = window.timings = {n, server, paint, trusted:event.isTrusted, click:performance.now()};
        const response=await fetch("/save",{method:"POST",body:value,headers:{"X-Lab-Number":String(n)}});
        stamps.response=performance.now();
        if (paint) await new Promise(resolve=>setTimeout(resolve,paint));
        stamps.changing=performance.now();
    """.replace("DELAYS", json.dumps(DELAYS)),
    )
    marker = 'document.querySelector("output").textContent="Saved";'
    assert bench.FORM.count(marker) == 1
    bench.FORM = bench.FORM.replace(marker, marker + "stamps.changed=performance.now();")
    assert "if(!event.isTrusted) return;" in bench.FORM
    if mode == "probe":
        bench.START_PROBE += "\n" + (HERE / "receipt.py").read_text(encoding="utf-8")
    main = bench.main

    def verify():
        main()
        assert set(measured) == set(range(32))
        bench.write(folder / name / "server.json", measured)

    bench.main = verify


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    arm, name, mode = sys.argv[2:]
    assert mode in ("stock", "probe")
    run.cycle.trial.prepare = prepare
    run.cycle.trial.cell(folder, folder.parent / arm, name, 32, mode)
