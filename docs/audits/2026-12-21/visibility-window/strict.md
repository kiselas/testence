# S8-149 · One native text read with Playwright diagnostics

Base `ee7051e`, Windows 11 build 26300, CPython 3.13.11. The development
environment uses Playwright 1.62.0 with headless Chromium 151.0.7922.34.
The separate compatibility environment uses Playwright 1.49.0 with
Chromium 131.0.6778.33 on synthetic pages. Fresh serial processes,
ephemeral CDP ports. All paths below are relative to the Testence
worktree unless indicated.

## Decision and boundaries

Keep ordinary collection semantics. The [prototype](collection.md)
guarded the number of matches with an exception that lost the list
of ambiguous nodes. The new selector in `src/testence/engine/rendered_text.py`
uses three synchronous arms within one Playwright query. Reset the
candidate list, collect the original nodes matching the existing text
filter, then take the list and clear the reference. If more than one
node matched, pass them all to Playwright for native strictness even
when some contain only hidden text. A single match must have rendered
text and pass Playwright's own visibility check. This removes a driver
round trip for a ready result. It never caches a confirmation across
polls. A failed operation is never replayed through another implementation.

`src/testence/engine/playwright_cdp.py` retains the deadline across
matcher construction, selector setup, native polling and delivery.
A timeout becomes an assertion failure. Strictness remains an
inconclusive UI observation. Different values in the same collection
are still allowed. Use [unique mode](unique.md) for a single record.
The first experiment broke a raw CSS frame transition inside `or_`.
Raw frame transitions anywhere in the target chain and non-native
wrappers keep the existing two-stage path, selected before dispatch.
Normal frame contexts share a live FrameLocator across all arms.

### Synthetic proof

[Collection tests](../../../../tests/test_collection_text.py) exercise
native three-element diagnostics, including a hidden copy and a visible
box with hidden text, Unicode, selector delimiters, traces, live frame
replacement, ambiguous frames, shadow roots and a duplicate arriving
during layout. The initial four red checks were for the new single-read
and setup-deadline behavior. The previous behavior still needed a second
read exactly at the boundary. The combined read accepts delivery at
250 ms and rejects 251 ms under a 250 ms budget. No zero timeout is sent.

The oldest supported driver needed its full Chromium package. The
shell-only attempt produced 32 setup errors, six failures and 49 passes.
After installing the matching full browser, 87 baseline cases passed.
The first collection build passed 101 cases on each driver. After
the raw-frame correction and late-wait change, all 132 targeted cases
passed on 1.49.0 in 27.87 s.

### Late notification

The 1.49.0 driver uses the fixed polling intervals in its installed
`lib/server/frames.js`. After a poll at about 270 ms, the next pause is
500 ms even in a short wait. The first legacy experiment stopped at the
old path after the combined path happened to catch the first notification.
A new diagnostic series recorded all observations, including misses,
without repeating any action. At 2750 and 5250 ms both arms missed the
notification in all four legacy trials. Actual durations were 223.7,
235.3, 236.6 and 235.4 ms. Chromium independently recorded Ready then
Expired in every trial.

For native Playwright 1.49.0 only, `playwright_wait.py` identifies this
backoff. After the first 1800 ms, cap native visibility windows at
375 ms for up to 21 splits. This covers the usual 10 s budget without
unbounded extra dispatch on longer waits. A caller's shorter deadline
still wins. Short waits, trace mode, hidden and attached probes and
other driver versions retain their existing schedules. The fixed path
can send more driver requests during long unsuccessful waits. It does
not promise detection of every transient, particularly under load.
Both legacy orders caught all eight pulses after the change. The final
1.62.0 series caught all four, retaining its original schedule.

## Timing

[Bound calls](strict_bound.py) alternate the path in blocks and reverse
the order in a second process. Each arm issues 1000 `Actions.expect_text`
calls with four address shapes, real step recording, distinct assertion
IDs and a neighboring 48 beside the expected 4. Outside the timer, the
probe validates every binding through `ui_steps` and requires failed
hidden content and inconclusive duplicates in both ledgers. Temporary
ledgers are discarded. No application, test setup or network time is
included.

| Run | Two reads ms | Combined ms | Combined faster | p95 ms before → after |
| --- | ---: | ---: | ---: | ---: |
| A | 7502.10 | 5975.71 | 964/1000 | 10.27 → 8.05 |
| B | 7585.31 | 6177.84 | 952/1000 | 10.38 → 8.39 |

Mean savings were 1466.93 ms per 1000 ready bound **assertions**,
19.45% pooled. This is not a measurement of 1000 tests.

[Delayed checks](strict_collection.py) use the same engine, matcher,
timeout, layout selector and UI source. A local patch selects the real
two-stage fallback before each baseline read. Each process runs 180
matched pairs with alternating treatment order, 32 ready reads and
88 delays per size across two processes. M/N use static neighboring rows.
O/P change the jitter seed and redraw 32 unrelated queue counters every
33 ms. The latter recorded 443–596 redraws per size. Host CPU samples
at the process boundaries were 5/13/7% and 63/43/31%. These are
observations under different load, not controlled CPU quotas. The
analysis checks pair identity, clock brackets, cell position, text and
layout. Maximum clock uncertainty was 1.80 ms.

| Size | Pairs | Wall ms before → after | Saved | p95 lag ms before → after | Renderer CPU before → after ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 240 | 26779.22 → 26228.31 | 2.06% | 35.82 → 33.38 | 7188.88 → 7534.93 |
| 50 | 240 | 26909.76 → 26351.21 | 2.08% | 36.37 → 34.72 | 13250.72 → 12632.84 |
| 1000 | 240 | 45266.87 → 38933.58 | 13.99% | 107.10 → 79.14 | 47054.93 → 40456.98 |
| All | 720 | 98955.85 → 91513.10 | 7.52% | 97.81 → 68.53 | 67494.53 → 60624.76 |

M/N saved 7.12% and O/P saved 7.92%. Overall renderer CPU fell 10.18%.
Main-thread task time fell 11.83%, with 25397 measured CSS reads
instead of 29574. **One-row renderer CPU rose 4.81%** despite lower
wall time. In the 50-row redraw group p95 lag rose by 0.96 ms, within
the clock uncertainty. The measured mix is synthetic. S8-150 should
isolate the extra cost of empty collection polls and check that any
reduction still detects delayed updates and late pulses.

The [pooled analysis](strict_summary.py) places the excess on later
one-row updates. Renderer CPU fell 16.14% on 64 ready pairs and 1.63%
on 96 pairs below 100 ms. On the other 80 pairs, CPU increased from
4592.19 to 5005.77 ms (+9.01%) despite 14.39% fewer CSS reads.
The intervals come from the requested delays. No sample was removed.

## Reproduction and receipts

Use a fresh output directory for each experiment. The paths used here
belong to ignored local data. Run the compatibility block in a separate
PowerShell process to keep its environment isolated. Earlier checkpoints
are in `red-collection.log`, `v1.log`, `old-baseline.log`, `old-real.log`,
`old-v1.log`, `old-v2.log`, `pulse-old.log` and `pulse-red149.log`. The
last two predate the change to the late polling schedule.

```powershell
$z='D:/Projects/testence-s873/outputs/s8149-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync python "$d/strict_bound.py" "$z/bound-a.jsonl" *> "$z/bound-a.log"
uv run --no-sync python "$d/strict_bound.py" "$z/bound-b.jsonl" --reverse *> "$z/bound-b.log"
uv run --no-sync python "$d/strict_collection.py" "$z" mn *> "$z/strict-mn0.log"
uv run --no-sync python "$d/strict_collection.py" "$z" mn --reverse *> "$z/strict-mn1.log"
uv run --no-sync python "$d/strict_collection.py" "$z" mn --summary *> "$z/strict-mn2.log"
uv run --no-sync python "$d/strict_collection.py" "$z" op --redraw --seed 8150 *> "$z/strict-op0.log"
uv run --no-sync python "$d/strict_collection.py" "$z" op --redraw --seed 8150 --reverse *> "$z/strict-op1.log"
uv run --no-sync python "$d/strict_collection.py" "$z" op --redraw --seed 8150 --summary *> "$z/strict-op2.log"
uv run --no-sync python "$d/strict_summary.py" "$z" *> "$z/pooled.log"
uv run --no-sync python "$d/strict_collection.py" "$z" mn --pulse --reverse *> "$z/pulse-main-final.log"
```

With the same directory variables in the compatibility shell, use
only isolated synthetic tabs.

```powershell
uv venv --python .venv/Scripts/python.exe "$z/pw149"
$py="$z/pw149/Scripts/python.exe"
uv pip install --python $py 'playwright==1.49.0' 'pytest>=8.0' 'jsonschema>=4.23' *> "$z/pw149-setup.log"
$env:PLAYWRIGHT_BROWSERS_PATH="$z/pw149-browsers"
$env:PYTHONPATH="$PWD/src"
& $py -m playwright install chromium *> "$z/pw149-full.log"
& $py -m pytest -q -p no:cacheprovider --basetemp="$z/old-v3" tests/test_collection_text.py tests/test_text_wait_budget.py tests/test_unique_text.py tests/test_playwright_wait.py --tb=short *> "$z/old-v3.log"
& $py "$d/strict_collection.py" "$z" mn --pulse --reverse *> "$z/pulse-short149.log"
& $py "$d/strict_collection.py" "$z" mn --pulse *> "$z/pulse-old-final.log"
```

### Regression on Playwright 1.62.0

```powershell
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion-149.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa-149.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all149" --tb=short *> "$z/all149.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex149" --tb=short *> "$z/ex149.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc149" --tb=short *> "$z/doc149.log"
```

The latency controls rejected hidden text and duplicate matches.
Ready text p50/p95 through Actions was 4.74/5.73 ms, delayed text
39.87/41.78 ms across 32 observations each. The 20-iteration SPA
control measured Actions fill at 9.17/10.81 ms and mutation response
at 28.18 ms.

Full regression passed 2489 tests in 1096.85 s. Four platform skips
cover unavailable Windows links, PID reuse and the POSIX process
table. One expected pytest warning came from the parameter-ID exposure
test. The headless examples passed five in 6.22 s, excluding the
opt-in failure demo. Ruff format and check passed, mypy passed on 136
source files and the focused documentation run passed 14 tests.

Next verify the 23 NextDish menu scenarios with both algorithms and
preserve the failed CORE-041 UI and API assertions in the comparison.
The separate count experiment in S8-150 stays outside the engine.
