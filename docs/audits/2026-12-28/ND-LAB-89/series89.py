"""One real Save per worker. Compare the same typed proof with a dialog close in between."""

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

REV = "a8a4b0f8cd372f09bd83b68b49fbd1848a59feed"
CASES = ("reference", "stable", "delayed", "helper")
ARMS = ("base", "check")
SELECTOR = "dialog.serving-dialog[open]"


def condition(group, index, case):
    k = CASES.index(case)
    if group == "early":
        return (0, 0, 5, 0)[k], ""
    if group == "save":
        return random.Random(89014 + 13 * index + k).randrange(40, 89), ""
    if group == "late":
        return random.Random(89191 + 13 * index + k).randrange(104, 284), ""
    assert group == "fault"
    return 58, ("stuck", "duplicate", "wrong", "overlay")[k]


def page(original, group, index, case):
    delay, defect = condition(group, index, case)
    source = original(case)
    opening = '<dialog open class="serving-dialog">'
    button = "<button>Save</button>"
    assert source.count(button) == 1
    source = source.replace(button, opening + button + "</dialog>")
    rows = 1000 if case in ("delayed", "helper") else 2
    source += "<section>" + "<div>Item</div>" * rows + "</section>"
    before = """if (!event.isTrusted) return;
    const modal = document.querySelector("dialog");
    const mark = window.times89 = {click: performance.now(), open: modal.open};
    """
    code = """
    mark.response = performance.now();
    const commit = () => {
        mark.before = performance.now();
        if (FAULT !== "stuck") {
            if (REMOVE) modal.remove();
            else modal.close();
        }
        mark.closed = performance.now();
        mark.reason = modal.isConnected ? (modal.open ? "stuck" : "closed") : "removed";
        document.querySelector('output').textContent = FAULT === "wrong" ? "Pending" : "Saved";
        mark.text = performance.now();
    };
    if (WAIT) setTimeout(commit, WAIT);
    else commit();
    """
    code = code.replace("WAIT", str(delay)).replace("FAULT", json.dumps(defect))
    code = code.replace("REMOVE", json.dumps((CASES.index(case) + index) % 2 == 1))
    start = ".onclick=async()=>{"
    end = "document.querySelector('output').textContent='Saved'"
    assert source.count(start) == source.count(end) == 1
    source = source.replace(start, ".onclick=async(event)=>{" + before).replace(end, code)
    if defect == "duplicate":
        source += (
            opening.replace("<dialog ", '<dialog style="left:600px;pointer-events:none" ')
            + "Another dialog</dialog>"
        )
    elif defect == "overlay":
        source += '<div style="z-index:3000;position:fixed;inset:0;background:#111"></div>'
    return source


def test_source(bench):
    match = '    ex.expect_text(Target("testid","message")'
    assert bench.TEST.count(match) == 1
    return bench.TEST.replace(match, f'    ex.expect_hidden(Target("css",{SELECTOR!r}))\n' + match)


def child(out, project, group, index, watch):
    sys.path.insert(0, str(project / "bench"))
    import persistence_proof as bench

    import testence

    assert Path(testence.__file__).resolve().parents[1] == project / "src"
    assert list(CASES) == bench.VALID
    original = bench.form_html
    bench.form_html = lambda case: page(original, group, index, case)
    source = test_source(bench)
    if watch != "plain":
        bench.FORM_OBSERVER += "\n" + (HERE / "watch89.py").read_text(encoding="utf-8")
    try:
        result = bench.run(
            out, bench.VALID, test=source, channel=series83.CHANNEL, check_integrity=True
        )
    except AssertionError as error:
        assert group == "fault" and error.args == (out / "pytest.log",)
        return
    assert group != "fault" and result["pytest"] == result["quality"] == 0
    assert result["results"] == dict.fromkeys(CASES, "verified") and result["form_checks"] == 4


def series(root, name, group, count, watch):
    dest = root / name
    dest.mkdir()
    for i in range(count):
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            path = dest / f"p{i}-{arm}"
            project = root / arm
            kind = (
                "plain"
                if watch == "overhead" and arm == "base"
                else ("driver" if watch == "overhead" else watch)
            )
            assert kind in ("plain", "driver", "renderer", "clock")
            env = dict(os.environ, PYTHONPATH=str(project / "src"), LAB89_MODE=kind)
            if kind == "driver":
                meter = (HERE / "meter89.cjs").as_posix()
                env["NODE_OPTIONS"] = env.get("NODE_OPTIONS", "") + f' --require="{meter}"'
                env["LAB89_DIR"] = str(path)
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
                        kind,
                    ],
                    env=env,
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
                elapsed = time.perf_counter() - start
            (path / "external.json").write_text(json.dumps(elapsed * 1000))
            print(name, path.name, round(elapsed, 4), flush=True)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        series83.BASE = REV
        series83.archive(root, REV)
    elif mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]), sys.argv[6])
    else:
        series(root, mode, sys.argv[3], int(sys.argv[4]), sys.argv[5])
