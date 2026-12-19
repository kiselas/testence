# S8-78. Separate the cost of failed and successful engine operations

A wait total can be dominated by a few errors at the assertion deadline.
Optimising a successful selector and shortening a deadline have different
effects on evidence. Keep deadlines unchanged. Measure the engine calls
themselves, including successful calls inside a failed test and failed
calls caught by a passing test.

## Scope and invariants

- The pytest plugin partitions each existing top-level operation group
  before clipping the five slowest examples. It adds no browser commands.
  Only literal Boolean outcomes determine success and failure. HTTP status,
  test execution and assurance remain independent.
- `timing_waits.py` checks both the operation counts and time in tenths of a
  millisecond against each group and the full event. Missing classification
  is unknown, even when a legacy top sample failed. Inconsistent partitions
  and unfinished ledgers suppress the breakdown. Grouping by the public
  operation names folds custom labels into `other`.
- `timing.py`, `timing_aggregate.py` and the pytest terminal expose counts,
  costs and dominant operations. The timing comparison keeps both runs.
  Aggregate engine milliseconds may overlap across workers. They cannot be
  subtracted from elapsed suite time to predict a speedup.
- Regression tests in `tests/test_wait_outcomes.py` include a 0.1 ms failure
  outside the five slowest examples and an excluded nested 300 ms failure.
  The accepted split is 900.6 ms successful, 1000.2 ms failed and 20.5 ms
  unknown. `tests/test_timing_aggregate.py` simulates 1,000 tests on four
  workers with 1,000 operations per bucket (5, 10 and 10 seconds). Truncation
  must return null. These are synthetic inputs, not production measurements.

## Reproduction

Base `69ca13e72ed46eca0bc88cc1214ad46daf3fc708`, Windows 11 build 26300,
Python 3.13.11, pytest 9.1.1, Playwright 1.62.0, Chrome 151.0.7922.34.
One series at a time. Local logs and temporary directories are under
`outputs/s878-20261219/`. Use an unused directory for every replay.

```powershell
$z = "$PWD/outputs/s878-$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory "$z/tmp"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_wait_outcomes.py --basetemp="$z/red-tmp" --tb=short
# After instrumentation
uv run --no-sync pytest -q tests/test_wait_outcomes.py --basetemp="$z/green-tmp" --tb=short
uv run --no-sync pytest -q tests/test_wait_outcomes.py tests/test_timing_aggregate.py tests/test_timing_workload.py tests/test_profiling.py tests/test_reference_and_timing.py tests/test_page_reuse.py tests/test_api_only.py tests/test_session_timeline.py --basetemp="$z/focused2-tmp" --tb=short
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync python bench/spa_latency.py
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/examples-tmp"
uv run --no-sync pytest examples -q -n 2 --testence-headless --basetemp="$z/parallel-tmp"
uv run --no-sync pytest -q --basetemp="$z/full-tmp"
```

| Evidence | Result |
|---|---|
| red.log and green.log | 12 failed in 0.32 s before implementation, 12 passed in 0.28 s after |
| focused.log and focused2.log | 127 passed and one failure in terminal rendering for an operation without `detail`. Read the optional field safely. All 128 passed in 33.15 s |
| format.log, lint.log, types.log | Ruff format and check passed, mypy passed |
| spa.log | 20 iterations, actions fill median 9.62 ms, fast fill median 9.81 ms, mutation response 34.08 ms. Single diagnostic sample |
| examples.log · r-20261219-161750-3eb481 | 5 passed, 1 skipped in 8.50 s. 30 successful operations, 2626.9 ms |
| parallel.log · r-20261219-161759-05dbaf | 5 passed, 1 skipped in 6.39 s. 30 successful operations, 2598.5 ms |
| full.log · r-20261219-161806-878b90 | 2,160 passed, 4 skipped, 1 warning in 1067.35 s. The parameter-ID exposure test emitted the warning |

## Local application check

The local ND-058 fixture used the 04f436f9 application, a synthetic owner,
Vite, Uvicorn and a fresh Chromium context per case. The test branch records
the commands and exact scenario bindings in its own Markdown and run receipt.
From its suite directory with this checkout's Python environment, for each
of `nd058-029`, `nd058-030` and `nd058-031`, run

```powershell
$tv = "D:/Projects/testence-s873/.venv/Scripts/python.exe"
uv run --no-project --python $tv testence timing "runs/$id" --json
uv run --no-project --python $tv testence timing "runs/$id" --aggregate --json
```

The two reports agreed exactly for each run. Private evidence stays under
the application suite's ignored `runs/<id>/run.jsonl` and
`.local/<id>-op{0,1}.json`.

| Run | Successful calls | Failed calls | Unknown | Independent verdict |
|---|---:|---:|---:|---|
| 029, legacy | 0 | 0 | 769 in 131439.8 ms | 43 verified, 11 violated |
| 030, first owner pilot | 506 in 40068.4 ms | 2 in 20016.6 ms | 0 | 5 verified, 2 violated, 11 inconclusive |
| 031, corrected pilot | 516 in 34796.9 ms | 0 | 0 | 17 verified, 1 violated |

The initial pilot passed lists directly into the dictionary-based
`Actions.verify`. It also assumed card display survived a venue change.
The two engine errors came from text expectations. After wrapping the
complete lists in named fields and selecting cards explicitly, all 516
engine calls succeeded. A missing published tag still violated the API
assertion. The pilot changed the order of the tag checks to isolate the
failure. These runs cannot establish a speedup.

Negative control `nd058-032` overwrote a saved price from a second tab.
Both UI assertions passed and only `menu-admin.ru.core-043.stored`
failed in 6.58 s. An ordinary edit passed in 031. Neither run had integrity
errors. This reproduces a lost update without replacing the UI save or
modifying the fresh read.

## Next measurements

1. In 031, 84 successful visibility checks cost 13885.6 ms, ahead of
   105 clicks at 6523.5 ms. Split navigation-to-ready time from locator
   overhead on the same route. Compare warm and cold loads separately,
   recording median and p95 over alternating pairs. Keep even small
   repeatable savings if every outcome and control agrees.
2. Detect direct list arguments to `verify` before browser launch and
   report file, line and a named-field example. Test literals and dynamic
   values, retaining full list equality, without reading user data.
3. Before any performance change, reproduce the stale-render and lost-update
   controls and compare assertion IDs, sources and outcomes. Reject a gain
   that silently omits a variant or a fresh read.
