"""CORE-266. Compare the unchanged synthetic CSV metric contract on two reader revisions."""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter as clock
from types import ModuleType

import report_checks as current
from stand.check_reports import SOURCE


def previous(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("previous_reader", path / "report_checks.py")
    if not spec or not spec.loader:
        msg = "Missing prior report reader checkout"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    old = previous(Path(sys.argv[1]).resolve(strict=True))
    reference = current.expected_file("csv")
    pairs = []
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "sample.csv"
        for index in range(8):
            positive = index % 4 in {0, 3}
            path.write_text(
                SOURCE if positive else SOURCE.replace("80,4,5", "80,3,5"), encoding="utf-8-sig"
            )
            results = []
            times = {}
            for name in ("old", "new") if index % 2 == 0 else ("new", "old"):
                reader = old if name == "old" else current
                start = clock()
                data = reader.read_file(path)
                times[name] = round((clock() - start) * 1000, 2)
                if (data == reference) != positive or set(data) != {"metrics", "sections"}:
                    msg = "Incorrect CSV decision"
                    raise RuntimeError(msg)
                results.append(data)
            if results[0] != results[1]:
                msg = "CSV metrics changed"
                raise RuntimeError(msg)
            pairs.append(times)
    sys.stdout.write(
        json.dumps({"pairs": pairs, "median_saved_ms": median(t["old"] - t["new"] for t in pairs)})
        + "\n"
    )


if __name__ == "__main__":
    main()
