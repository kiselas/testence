"""Two ordered guest appearances after the checked Save flow, four workers."""

import copy
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-83"))
import series83  # noqa: E402

REV = "4aaaed5b19d9078f8a0c98e1129e12a8b4fbb2de"
ARMS = ("base", "check")
CASES = ("reference", "stable", "delayed", "helper")
SPECS = (("first", "Invite", "Ada", "visible"), ("both", "Join", "Ada and Bo", "first"))
SEED = 87117


def selector(state, name):
    return f'#guests li#{state}:text-is("{name}")'


def specification(bench):
    plan = copy.deepcopy(bench.PLAN)
    test = bench.TEST.replace(
        'claims=["visible","stored"]', 'claims=["visible","stored","first","both"]'
    )
    for state, button, name, previous in SPECS:
        target = selector(state, name)
        plan["scenarios"][0]["claims"].append(state)
        plan["claims"].append(dict(id=state, statement=f"{name} in the guest list", oracles=["ui"]))
        plan["assertions"].append(dict(id="a." + state, claim_id=state, oracle="ui"))
        plan["x-testence-ui"]["a." + state] = dict(
            check="expect_visible",
            target=f"css={target!r}",
            actions_after="a." + previous,
            actions=[dict(method="click", target=f"role='button' name='{button}'")],
        )
        test += f'    ex.click(Target("role","button",name="{button}"))\n'
        test += f'    ex.expect_visible(Target("css",{target!r}), assertion_id="a.{state}",claim_id="{state}")\n'
    return plan, test


def conditions(group, index, variant):
    i = CASES.index(variant)
    rng = random.Random(SEED + index * 13 + i)
    if group == "early":
        return [(0, 0), (47, 105), (407, 668), (215, 958)][i], ""
    if group == "long":
        return [rng.randrange(8100, 8420), rng.randrange(8700, 9020)], ""
    if group == "fault":
        return [40, 260], ("absent", "duplicate", "hidden", "overlay")[i]
    if group == "brief":
        return [25, rng.randrange(2200, 2880)], "brief"
    assert group == "late"
    return [rng.randrange(2030, 2680), rng.randrange(2420, 3260)], ""


def form(original, group, index, variant):
    delays, fault = conditions(group, index, variant)
    code = (HERE / "guests87.js").read_text(encoding="utf-8")
    code = code.replace("DELAYS", json.dumps(delays)).replace("FAULT", json.dumps(fault))
    rows = 1000 if variant in ("delayed", "helper") else 2
    return (
        original(variant)
        + '<button id="invite">Invite</button><button id="join" style="position:absolute;left:440px;top:8px">Join</button>'
        + '<ul id="guests"></ul><div>'
        + "".join(f"<div class='row'>Dish {i}</div>" for i in range(rows))
        + "</div><script>"
        + code
        + "</script>"
    )


def child(out, project, group, index):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parent.parent == project / "src"
    plan, test = specification(bench)
    original = bench.form_html
    bench.form_html = lambda variant: form(original, group, index, variant)
    bench.FORM_OBSERVER += "\n" + (HERE / "observe87.py").read_text(encoding="utf-8")
    assert list(CASES) == bench.VALID
    try:
        result = bench.run(
            out, bench.VALID, test=test, plan=plan, channel=series83.CHANNEL, check_integrity=True
        )
    except AssertionError as error:
        assert group in ("fault", "brief") and error.args == (out / "pytest.log",)
        return
    assert group != "fault" and result["pytest"] == result["quality"] == 0
    assert result["results"] == dict.fromkeys(CASES, "verified") and result["form_checks"] == 4


def prepare(root, new):
    series83.BASE = REV
    series83.archive(root, new)
    if new != REV:
        return
    path = root / "check/src/testence/engine/playwright_cdp.py"
    source = path.read_bytes()
    target = b"        for window in (*early, 250, 250, 250, 250, 250, *tail):"
    assert source.count(target) == 1
    code = b"""        if tail is _LONG_VISIBILITY_WINDOWS and not text:
            tail = (490,) * 16
"""
    if b"\r\n" in source:
        code = code.replace(b"\n", b"\r\n")
    path.write_bytes(source.replace(target, code + target))


def series(root, name, group, count):
    dest = root / name
    dest.mkdir()
    for i in range(count):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            path = dest / f"p{i}-{arm}"
            project = root / arm
            with path.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        __file__,
                        str(path),
                        "child",
                        str(project),
                        group,
                        str(i),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=300,
                    env=dict(os.environ, PYTHONPATH=str(project / "src")),
                )
                elapsed = time.perf_counter() - start
            (path / "external.json").write_text(str(elapsed))
            print(name, path.name, round(elapsed, 4), flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        prepare(root, sys.argv[3] if len(sys.argv) > 3 else REV)
    elif mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]))
    else:
        series(root, mode, sys.argv[3], int(sys.argv[4]))
