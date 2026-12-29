"""Count every duplicate, including empty and hidden rows, on larger lists."""

import json
import math
import os
import random
import sys
import time
from pathlib import Path
from statistics import median


def stats(values):
    return [round(median(values), 3), round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 3)]


def main(
    root, rev, *, source=None, bench=None, seed=479, sizes=(1, 32, 64, 128, 256, 512), pairs=40
):
    base = source or root / rev
    bench = bench or base / "bench"
    sys.path[:0] = [str(base / "src"), str(bench)]
    import row_count_scan as lab

    import testence

    assert Path(testence.__file__).resolve().parent.parent == base / "src"
    assert Path(lab.__file__).resolve().parent == bench
    rng = random.Random(seed)
    results = {}
    with lab.browser_engine() as engine:
        page = engine.native_page()
        scans = lab.queries(page)
        for size in sizes:
            for dense in (True, False):
                if size == 1 and not dense:
                    continue
                label = f"{size}-{'dense' if dense else 'sparse'}"
                extra = lab.ENTRY if dense else '<article hidden class="entry"></article>'
                page.set_content(lab.markup(extra * (size - 1) + lab.ENTRY))
                flags = "" if size == 1 else "d2,d3,d4,d5," if dense else "d2,"
                assert page.locator(lab.ROOT).count() == size
                order = [0, 1] * (pairs // 2)
                rng.shuffle(order)
                samples = [[], []]
                for i, first in enumerate([0, 1] * 3 + order):
                    for mode in (first, 1 - first):
                        start = time.perf_counter_ns()
                        result = lab.read(scans[mode])
                        elapsed = (time.perf_counter_ns() - start) / 1e6
                        assert result == flags + lab.READY, (label, i, mode, result)
                        decoded = lab.row.decode(result, [1, 2, 3, 4, 5])
                        expected = [None] * 5
                        if size > 1:
                            expected[1] = "ambiguous"
                            if dense:
                                expected[2:] = ["ambiguous"] * 3
                        assert decoded == expected
                        if i >= 6:
                            samples[mode].append(elapsed)
                delta = [b - a for a, b in zip(*samples, strict=True)]
                results[label] = samples
                print(
                    label,
                    stats(samples[0]),
                    stats(samples[1]),
                    stats(delta),
                    sum(d < 0 for d in delta),
                    flush=True,
                )
    (root / f"wide-{rev}.json").write_text(json.dumps(results))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
