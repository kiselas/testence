"""Cross the two revisions using the same reviewed Save fixtures as ND-LAB-85."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ND-LAB-85"))
import series85 as matrix  # noqa: E402

A = "850ca1a921f368a5c7119d7bb29bb47dbb424de0"
B = "a8a4b0f8cd372f09bd83b68b49fbd1848a59feed"

if __name__ == "__main__":
    assert __debug__ and os.environ.get("TESTENCE_DEBUG_PORT") == "0"
    assert not os.environ.get("ALLURE_TESTPLAN_PATH")
    root = Path(sys.argv[1]).resolve()
    mode = sys.argv[2]
    if mode == "prepare":
        matrix.series83.BASE = A
        matrix.series83.archive(root, B)
    else:
        assert mode in matrix.series83.CASES
        matrix.series(root, mode)
        matrix.check(root, mode)
