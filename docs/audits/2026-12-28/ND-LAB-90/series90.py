"""One replay with a combined click, frame and hidden-wait observer."""

import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / "2026-12-27"
sys.path.insert(0, str(HERE.parent / "ND-LAB-89"))
import series89 as lab  # noqa: E402

REV = "f53c4a2cfc8cf0bbfb6d7df67548615471ca74f4"


def observe(out, bench):
    os.environ.update(
        PYTEST_PLUGINS="nd_probe90",
        LAB44_DIR=str(out),
        LAB44_METER=(HERE.parent / "ND-LAB-77/clock.cjs").as_posix(),
        ORIGINAL_METER=str(LAB / "ND-LAB-44/meter.cjs"),
    )
    script = (HERE.parent / "ND-LAB-81/frames81.js").read_text(encoding="utf-8")
    bench.FORM_OBSERVER += f"""
@pytest.fixture(autouse=True)
def frames90(ex):
    ex.engine._require_page().add_init_script(script={script!r})
"""


def child(out, project, group, index, kind):
    if kind == "driver":
        sys.path.insert(0, str(project / "bench"))
        import persistence_proof as bench

        observe(out, bench)
    lab.child(out, project, group, index, kind)


if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not any(
        os.environ.get(key)
        for key in ("ALLURE_TESTPLAN_PATH", "PYTEST_PLUGINS", "LAB77_CONTROL", "LAB44_NODE")
    )
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        lab.series83.BASE = REV
        lab.series83.archive(root, REV)
        for arm in lab.ARMS:
            shutil.copyfile(LAB / "ND-LAB-44/probe.py", root / arm / "src/nd_probe90.py")
    elif mode == "child":
        child(root, Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]), sys.argv[6])
    else:
        # Keep the original scheduler, clocks, proof and command ordering.
        lab.__file__ = __file__
        lab.series(root, mode, sys.argv[3], int(sys.argv[4]), sys.argv[5])
