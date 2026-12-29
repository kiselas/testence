"""Only the instrumentation inside the synthetic document varies."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB48 = HERE.parent / "ND-LAB-48"
sys.path[:0] = [str(LAB48), str(HERE.parent / "ND-LAB-44")]
from driver import run  # noqa: E402
from series import run as pairs  # noqa: E402


def catalog(mode):
    assert mode in ("base", "clocks", "spin")
    script = (HERE / "clocks.js").read_text(encoding="utf-8")
    script = script.replace("MONITOR", "false" if mode == "base" else "true ")
    script = script.replace("CALIBRATE", "true " if mode == "spin" else "false")
    html = (LAB48 / "catalog.html").read_text(encoding="utf-8")
    slots = "ticks:[i,inserted,start,delay]"
    assert html.count(slots) == html.count("</script>") == 1
    return html.replace(slots, "ticks:[i,inserted,start,delay,...sample(i)]").replace(
        "</script>", script + "\n</script>"
    )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2 or sys.argv[2] == "reverse":
        assert len(catalog("base")) == len(catalog("clocks"))
        modes = ["base", "clocks"] if len(sys.argv) == 2 else ["clocks", "base"]
        pairs(root, modes, 8, driver=Path(__file__).resolve())
    else:
        run(root, "eager", catalog=catalog(sys.argv[2]))
