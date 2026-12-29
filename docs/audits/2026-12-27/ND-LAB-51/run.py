"""Paired first-action and uninstrumented catalog runs, 4 workers per process."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("ND-LAB-48", "ND-LAB-44")]
from driver import run  # noqa: E402
from series import run as pairs  # noqa: E402

CHANNELS = {"full": "chromium", "shell": "chromium-headless-shell"}


def main(root, mode):
    if mode in ("traced", "stock"):
        prefix = "" if mode == "traced" else "plain-"
        order = ["full", "shell"] if not prefix else ["shell", "full"]
        pairs(root, [prefix + k for k in order], 8, driver=Path(__file__).resolve())
        return
    stock = mode.startswith("plain-")
    if not stock:
        preload = (HERE / "launch.cjs").as_posix()
        os.environ["NODE_OPTIONS"] = os.environ.get("NODE_OPTIONS", "") + f' --require="{preload}"'
    channel = CHANNELS[mode.removeprefix("plain-")]
    run(root, "plain-eager" if stock else "eager", channel=channel)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
