"""Run from NextDish tests_e2e/testence. Synthetic editor timings only, no assurance."""

from time import perf_counter

from stand.probe_conflict import bundle, trial

WIDTHS = (1280, 390)


def main() -> None:
    reference = None
    for shared in (False, True, True, False):
        started = perf_counter()
        build_time = 0.0
        assets = None
        for width in WIDTHS:
            if assets is None or not shared:
                start = perf_counter()
                assets = bundle()
                build_time += perf_counter() - start
                if reference is None:
                    reference = assets
                elif reference != assets:
                    raise RuntimeError("Editor assets changed during the experiment")
            trial(assets, width)
        elapsed = perf_counter() - started
        print(f"shared={shared} build={build_time:.3f} total={elapsed:.3f}", flush=True)


if __name__ == "__main__":
    main()
