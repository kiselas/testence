"""Exercise the integrated selector and force the old duplicate arms for comparison."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def main(root):
    sys.path[:0] = [
        str(ROOT / "src"),
        str(HERE.parent / "ND-LAB-70"),
        str(root.parent / "nd-lab70/fca5a45/bench"),
    ]
    import row_count_scan as lab
    import wide

    import testence

    assert Path(testence.__file__).resolve().parent.parent == ROOT / "src"

    def both(page):
        checks = lab.fields()
        locators = {c.target: page.locator(c.target.value) for c in checks}
        args = page, page.locator("html"), locators, checks
        with patch.object(lab.row, "_count_in_place", return_value=False):
            old = lab.row.build_scan(*args)
        new = lab.row.build_scan(*args)
        assert "testence_scan=d5" in str(old) and "testence_scan=c5" in str(new)
        print("bytes", *[len(q._impl_obj._selector.encode()) for q in (old, new)], flush=True)
        return old, new

    lab.queries = both
    if len(sys.argv) > 2:
        for seed in map(int, sys.argv[2:]):
            wide.main(
                root,
                f"wide-{seed}",
                source=ROOT,
                bench=Path(lab.__file__).parent,
                seed=seed,
                sizes=(256, 512),
                pairs=100,
            )
        return
    with lab.browser_engine() as engine:
        lab.pairs(engine.native_page(), 200, 481)
    # Use the same distribution, expected flags and seed as ND-LAB-70.
    wide.main(root, "lab", source=ROOT, bench=Path(lab.__file__).parent)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve())
