"""Time fresh CLI processes over immutable synthetic receipts and compare every shared report."""

import json
import subprocess
import sys
from statistics import median
from time import perf_counter


def cli(module, *args, status=0):
    result = subprocess.run(
        [sys.executable, "-m", "stand." + module, *args],
        capture_output=True,
        check=False,
        timeout=45,
    )
    if result.returncode != status or not result.stdout:
        raise ValueError(f"{module} unexpected exit {result.returncode} or missing report")
    return json.loads(result.stdout)


def measure(paths, spec, control, expected, *, red):
    before, injected, after = paths
    separate, combined = [], []
    reference = None
    for order in ("ab", "ba", "ba", "ab"):
        for arm in order:
            start = perf_counter()
            if arm == "a":
                report = {
                    "delta": cli("compare", before, injected, "--control-delta", control),
                    "recovery": cli("compare", before, after, "--expectations"),
                    "baseline_ui": cli("review_ui", before, spec, status=int(red)),
                    "recovery_ui": cli("review_ui", after, spec, status=int(red)),
                }
                times = separate
            else:
                full = cli("review_cycle", *paths, spec, control, expected, status=int(red))
                report = {k: full[k] for k in ("delta", "recovery", "baseline_ui", "recovery_ui")}
                times = combined
            times.append(round((perf_counter() - start) * 1000, 2))
            if reference is None:
                reference = report
            if report != reference:
                raise ValueError("review changed")
    print(
        json.dumps(
            {
                "case": spec,
                "separate_ms": separate,
                "combined_ms": combined,
                "gain_pct": round((1 - median(combined) / median(separate)) * 100, 2),
            }
        ),
        flush=True,
    )  # noqa: T201


if __name__ == "__main__":
    for number, spec, control, assertion, red in [
        (
            302,
            "learner-advice",
            "advice-private-dialog",
            "training-learner.ru.core-289.privacy",
            False,
        ),
        (289, "banquet-selection", "blocked-map-pan", "banquets.ru.core-458.guest.swipe", True),
        (
            295,
            "banquet-confirm",
            "clipped-revoke-warning",
            "banquets.ru.core-459.access.visible",
            False,
        ),
    ]:
        measure(
            [f"runs/nd058-{n}" for n in range(number, number + 3)],
            f"specs/{spec}.md",
            control,
            assertion,
            red=red,
        )
