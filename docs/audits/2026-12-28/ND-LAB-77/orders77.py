"""Replay a small or long form with identical mandatory checks and optional clocks."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-76"))
from orders76 import run  # noqa: E402

REV = "e4a13b3"
FRAME = """
const timeline=window.lab77={frames:[],ticks:[]};
const now=()=>performance.now();
document.addEventListener("input",()=>{
    timeline.input=now();
    const frame=()=>{
        timeline.frames.push(now());
        if (!timeline.click && timeline.frames.length<200) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
    const timer=setInterval(()=>{
        timeline.ticks.push(now());
        if(timeline.click || timeline.ticks.length>=300) clearInterval(timer);
    },10);
},{capture:true,once:true});
document.addEventListener("click",event=>{
    timeline.click=now();
    timeline.trusted=event.isTrusted;
    timeline.visible=document.visibilityState==="visible";
},{capture:true,once:true});
"""


def prepare(bench, mode):
    run.folder = folder
    run.name = name
    run.prepare(bench, "probe" if mode != "stock" else "stock")
    if arm == "large":
        buttons = "".join(f"<button>Dish {i}</button>" for i in range(1000))
        bench.FORM = bench.FORM.replace("<label>", buttons + "<label>").replace(
            'querySelector("button")', 'querySelector("label + button")'
        )
        assert (
            bench.FORM.count("<button>") == 1001
            and 'querySelector("label + button").onclick' in bench.FORM
        )
    if mode != "stock":
        os.environ["ORIGINAL_METER"] = os.environ["LAB44_METER"]
        os.environ["LAB44_METER"] = (HERE / "clock.cjs").as_posix()
        os.environ["LAB77_CONTROL"] = mode
        bench.START_PROBE += "\n" + (HERE / "observe77.py").read_text(encoding="utf-8")
        assert bench.FORM.count("<script>") == 1
        bench.FORM = bench.FORM.replace("<script>", "<script>" + FRAME)
    assert "if(!event.isTrusted) return;" in bench.FORM


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    folder = Path(sys.argv[1]).resolve()
    name, arm, mode = sys.argv[2:]
    assert arm in ("small", "large") and mode in ("stock", "probe", "node", "browser")
    run.cycle.trial.prepare = prepare
    run.cycle.trial.cell(folder, folder.parent / REV, name, 32, mode)
