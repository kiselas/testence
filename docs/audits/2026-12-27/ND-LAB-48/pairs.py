"""Paired orders for a ready grid and one inserted after fill."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ND-LAB-44"))
from series import run  # noqa: E402

if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    arms = {"traced": ["eager", "late"], "stock": ["plain-late", "plain-eager"]}[mode]
    run(root / mode, arms, 6, driver=HERE / "driver.py")
