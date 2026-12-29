"""Balance browser startup and the static preflight in both order arms."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from bench import session_scale  # noqa: E402
from bench.loopback_integrity import check  # noqa: E402
from bench.session_scale_report import inspect_run  # noqa: E402

CHANNEL = "chromium-headless-shell"
CASES = 32
PAIRS = 4
MODES = ("static", "form")


def cell(folder, mode):
    if mode == "static":
        code = check(CHANNEL)
        if code:
            raise SystemExit(code)
    sys.argv = ["session_scale", "--out", str(folder), "--channel", CHANNEL, "--cases", str(CASES)]
    if mode == "form":
        sys.argv.append("--check-integrity")
    session_scale.main()


def series(root):
    root.mkdir()
    times = {}
    for i in range(PAIRS):
        for mode in MODES[:: (-1 if i % 2 else 1)]:
            out = root / f"p{i}-{mode}"
            with out.with_suffix(".log").open("x") as log:
                start = time.perf_counter()
                subprocess.run(
                    [sys.executable, "-B", __file__, str(out), mode],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=240,
                )
                times[out.name] = time.perf_counter() - start
            print(out.name, round(times[out.name], 3), flush=True)
            (root / "times.json").write_text(json.dumps(times))


def report(root):
    times = json.loads((root / "times.json").read_bytes())
    assert len(times) == PAIRS * 2
    reference = None
    checks = []
    pairs = []
    for i in range(PAIRS):
        pair = {}
        for mode in MODES:
            path = root / f"p{i}-{mode}"
            static = json.loads(path.with_suffix(".log").read_text().splitlines()[0])
            assert static["status"] == "ok" and static["channel"] == CHANNEL
            identity, summary = inspect_run(path, CASES, channel=CHANNEL)
            assert identity.pop("form_checks", None) == (CASES if mode == "form" else None)
            data = json.loads((path / "result.json").read_bytes())
            assert data["channel"] == CHANNEL and data["run_id"] == "session-" + path.name
            stamp = [identity, *[data[k] for k in ("test_sha256", "plan_sha256", "variant_sha256")]]
            if reference is None:
                reference = stamp
            assert reference == stamp and identity["assertions"] == 2 * CASES
            local = []
            for file in (path / "runs" / data["run_id"]).glob("run-gw*.jsonl"):
                for line in file.read_text(encoding="utf-8").splitlines():
                    e = json.loads(line)
                    if "form_integrity" in e:
                        local.append(e["form_check_us"] / 1000)
            assert len(local) == (CASES if mode == "form" else 0)
            checks.extend(local)
            pair[mode] = dict(
                process=times[path.name],
                pytest=data["clock"]["pytest_ms"] / 1000,
                through=data["clock"]["through_ci_ms"] / 1000,
                attempts=summary["worker_attempts"],
                check_ms=sum(local),
            )
        pairs.append(pair)
    for k in ("process", "pytest", "through"):
        diff = [p["form"][k] - p["static"][k] for p in pairs]
        print(k, [round(d, 4) for d in diff], round(median(diff), 4))
    print("form checks", len(checks), median(checks), sorted(checks)[-7], max(checks))
    (root / "summary.json").write_text(
        json.dumps(dict(pairs=pairs, identity=reference, checks=checks), indent=2)
    )


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    folder = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 2:
        series(folder)
        report(folder)
    elif sys.argv[2] == "report":
        report(folder)
    else:
        assert sys.argv[2] in MODES
        cell(folder, sys.argv[2])
