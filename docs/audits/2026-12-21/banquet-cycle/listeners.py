"""Compare local writer and Allure paths against the pre-change worktree revision."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from testence.evidence import EvidenceWriter
from testence.export.stream import AllureStream

CASES = 32
STEPS = 24
MARKER = "synthetic-omitted"


def previous(root: Path, package: str, module: str):
    source = subprocess.run(
        ["git", "show", f"13b048a:src/testence/{package}/{module}.py"],
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    path = root / f"{module}.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location(f"testence.{package}._before_{module}", path)
    if not spec or not spec.loader:
        raise ImportError(module)
    result = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = result
    spec.loader.exec_module(result)
    return result


def measure(root, mode, writer_type, stream_type, current):
    sink = []
    results = root / "allure"
    writer = writer_type(root, run_id="synthetic", worker="", redact_values=[MARKER])
    if mode == "listener":
        writer.add_listener(sink.append)
    elif mode == "stream":
        stream = stream_type(results, writer.run_dir)
        writer.add_listener(stream.consume if current else stream)
    started = perf_counter()
    with writer:
        writer.emit("run.start", testence="0.1.0", fingerprint={"os": "test", "python": "3.13"})
        for i in range(CASES):
            test = f"test_synthetic_{i}"
            writer.emit("test.start", test=test, file="tests/test_synthetic.py")
            for n in range(STEPS):
                step = f"s{n}"
                writer.emit(
                    "step.start",
                    test=test,
                    step=step,
                    intent="Сохранить шаблон",
                    depth=0,
                    target="role='button' name='Сохранить'",
                    details=[{"data": MARKER}],
                )
                writer.emit(
                    "step.end",
                    test=test,
                    step=step,
                    status="fail" if not i and n == STEPS - 1 else "ok",
                    duration_ms=2,
                    depth=0,
                )
            writer.emit("test.end", test=test, status="pass" if i else "fail", duration_ms=100)
        writer.emit("run.end", passed=CASES - 1, failed=1, duration_ms=CASES * 100)
    elapsed = perf_counter() - started
    text = writer.path.read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines()]
    if (
        MARKER in text
        or len(rows) != CASES * (2 * STEPS + 2) + 2
        or (mode == "listener" and rows != sink)
    ):
        raise ValueError("Unexpected ledger or listener output")
    if mode == "stream":
        outputs = [p.read_text(encoding="utf-8") for p in results.glob("*-result.json")]
        statuses = sorted(json.loads(data)["status"] for data in outputs)
        if any(MARKER in data for data in outputs) or statuses != ["failed"] + ["passed"] * (
            CASES - 1
        ):
            raise ValueError("Unexpected Allure output")
    return elapsed, [{k: v for k, v in row.items() if k != "ts"} for row in rows]


def main() -> None:
    with TemporaryDirectory() as folder:
        root = Path(folder)
        before = previous(root, "evidence", "writer").EvidenceWriter
        old_stream = previous(root, "export", "stream").AllureStream
        reference = None
        for mode in ("plain", "listener", "stream"):
            totals = [0.0, 0.0]
            for i, current in enumerate([False, True, True, False] * 2):
                elapsed, rows = measure(
                    root / f"{mode}-{i}",
                    mode,
                    EvidenceWriter if current else before,
                    AllureStream if current else old_stream,
                    current,
                )
                if reference is None:
                    reference = rows
                if rows != reference:
                    raise ValueError("Different normalized events")
                totals[int(current)] += elapsed
                print(mode, i, "after" if current else "before", round(elapsed, 4), flush=True)  # noqa: T201
            print(
                "total",
                mode,
                *[round(t, 4) for t in totals],
                round(100 * (1 - totals[1] / totals[0]), 2),
                flush=True,
            )  # noqa: T201


if __name__ == "__main__":
    main()
