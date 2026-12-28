"""Check actual serialized selectors and time just the one-off Python construction."""

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from statistics import median


def main(root, rev):
    base = root / rev
    sys.path[:0] = [str(base / "src"), str(base / "bench")]
    import row_count_scan as lab

    import testence

    assert Path(testence.__file__).resolve().parent.parent == base / "src"
    with lab.browser_engine() as engine:
        page = engine.native_page()
        page.set_content(lab.markup())
        fields = lab.fields()
        args = (
            page,
            page.locator("html"),
            {c.target: page.locator(c.target.value) for c in fields},
            fields,
        )
        arms = [lab.row.build_scan, lab.compact]
        patterns = [f(*args)._impl_obj._selector.encode() for f in arms]
        assert all(lab.read(f(*args)) == lab.READY for f in arms)
        values = [[], []]
        for i in range(-2, 20):
            for mode in (i % 2, 1 - i % 2):
                start = time.perf_counter_ns()
                for _ in range(100):
                    scan = arms[mode](*args)
                elapsed = (time.perf_counter_ns() - start) / 100000
                assert scan._impl_obj._selector.encode() == patterns[mode]
                if i >= 0:
                    values[mode].append(elapsed)
        for data, raw in zip(values, patterns, strict=True):
            print(rev, len(raw), hashlib.sha256(raw).hexdigest(), round(median(data), 2))
    (root / f"build-{rev}.json").write_text(
        json.dumps(dict(samples=values, selectors=[v.decode() for v in patterns]))
    )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
