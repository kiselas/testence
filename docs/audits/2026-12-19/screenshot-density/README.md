# S8-85 / S8-86 · Screenshot cost and density

## Proposal before implementation

A local QR-menu test needs both a custom viewport and device pixel ratio (DPR)
without changing the user agent or touch behaviour. On Chromium 151 a second
CDP session that changes device metrics after launch loses DPR 2 on capture.
The screenshot and subsequent checks can both see the wrong CSS breakpoint.

Use the existing emulation object to configure context density. Accept finite
numbers from 0.5 to 4, covering desktop zoom-out through high-density phones.
Reject invalid values and attached browsers before launch. Record the value
in the run fingerprint. Keep defaults and allow an explicit override of a
named device. No per-step CDP patch and no new capture path.

Require a real masked and unmasked PNG with the expected pixel dimensions,
CSS colour, mask colour and pre/post DPR, media query, viewport and scroll
position. Check a fresh context and fractional density. Run the existing
latency benchmark and regression suite. A speed shortcut would also need
identical pixels and page state across every sample, including negative
controls. Keep the existing capture path on any discrepancy.

## S8-85 · Cost of six viewport screenshots

Local synthetic QR menu, branch codex/nextdish-testence-local at 991973d5
(the pilot preceded the commit, with lint-only probe cleanup afterwards).
The normal run nd058-066 spent 380.4 ms on six photos, 64.4 ms on 20
geometry reads and about 2036 ms on two modal disappearance waits in
11394.9 ms of test time. The later paired probe nd058-069 preserved
the original Playwright photos and all 75 bound outcomes, including four
failures for background scroll and console/network errors at two widths.

In `tests_e2e/testence` with the isolated local stand, credentials loaded
by the stand helper and `$tv` pointing to this worktree's interpreter:

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$env:ND058_RUN_ID='nd058-069'
$env:PYTHONPATH="$PWD"
uv run --no-project --python $tv testence run --project . --run-id nd058-069 -- -p stand.bench_qr test_qr_layout.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-069 -q --tb=short --durations=4
uv run --no-project --python $tv testence inspect runs/nd058-069 --json
```

Six orders per state, three modes, 108 captures. Timing includes decoding
the CDP base64 transfer and excludes subsequent PNG comparison. Reject on
any differing dimension or RGBA byte. Six triplets differed from Playwright
for both CDP modes (desktop menu four, desktop dish two). Capture is serial,
so frame changes could explain the differences. No assumption of identical
rendering. Results below include just the 30 equal triplets.

| Mode | Median ms | Total ms | Bytes |
| --- | ---: | ---: | ---: |
| Playwright screenshot | 45.03 | 1342.99 | 1567608 |
| Separate CDP session, PNG | 34.70 | 1101.28 | 1567608 |
| Same with optimizeForSpeed | 30.07 | 896.05 | 2419551 |

The last row saved 33.3% on those captures and used 54.3% more space.
This is no estimate for a full suite. The normal and instrumented pytest
processes took 11.57 s and 16.40 s respectively. Keep the existing path.
Local evidence in the application suite under `.local/nd058-069-png.json`,
`.local/nd058-069-inspect.json` and `runs/nd058-06{6,9}/run.jsonl`.
Controls nd058-067 and nd058-068 caught a clipped title and an obscured price
even with all 44 UI observations passing in both cases.

The application at 04f436f9 schedules close 1000 ms after adding a dish
(`frontend/src/components/DishModal.vue`, `handleAddToCart`). Inspect the
two step.end durations immediately after adding two servings. They were
1022.1 / 1014.0 ms in nd058-066, 1061.5 / 1015.6 ms in nd058-069 and
1012.4 / 1011.4 ms in nd058-073. Across these six samples a large part
of each wait is deliberate. Subtracting the timer does not isolate
protocol cost because the timer begins inside the previous click.
Preserve the timer and assertion. Prioritize a separate experiment
on first visible text after navigation.

## S8-86 · Negative controls

Windows 11 build 26300, Python 3.13.11, Playwright 1.62.0, bundled Chromium
151.0.7922.34, Pillow 12.3.0. Framework base 6523212. Ignored directory
`outputs/s886-20261219` contains the original probes and logs. From there
run `../../.venv/Scripts/python.exe css.py` and
`../../.venv/Scripts/python.exe engine.py`. Use a 390 × 844 viewport at
scrollY 327. The synthetic page is lime at 2 dppx and red below it.

* Context created at DPR 2, normal Playwright capture gave a lime 780 × 1688
  PNG and preserved the CSS. A separate CDP capture without clip returned
  lime at 390 × 844. Adding clip on that session turned CSS red and changed
  DPR to 1 even two animation frames later and after detach. Clip scale 2
  recovered the dimensions alone. Both PNG speed modes had this problem.
* On the original engine, setting DPR 2 **after** launch via an independent
  `Emulation.setDeviceMetricsOverride` produced lime before capture. The
  engine screenshot was red at 390 × 844 and left DPR 1, with and without
  the mask. The mask itself painted black correctly. This unsupported
  out-of-band override is still unsafe. Affected suites must choose
  density at context creation. No automatic change to existing tests.
* The Playwright 1.62.0 bundled Chromium path in `lib/coreBundle.js`
  (screenshot preparation around 21258 and capture around 37180) handles
  fonts, masks, restoration and viewport clipping. A raw protocol call
  on a different session does not share those guarantees.

## Verification

The change is confined to the existing emulation validator and context
option expansion in `src/testence/engine/playwright_cdp.py`. The existing
settings, pytest fixture, device descriptor, sibling, session reset and
run fingerprint paths carry it. No change to unconfigured contexts,
screenshot collection, deadlines or assertions. Regression cases in
`tests/test_emulation.py` include a fresh context and sibling at DPR 1.5,
native PNGs at DPR 2, both range boundaries, invalid input and attach.

PowerShell from `D:/Projects/testence-s873`, using the locked editable
environment, one command at a time. Use a new directory for the next run.

```powershell
$z="$PWD/outputs/s886-20261219"
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_emulation.py tests/test_browser_reuse.py tests/test_redaction_policy.py --basetemp=$z/focused-tmp
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync python bench/spa_latency.py
uv run --no-sync pytest examples -q --testence-headless --basetemp=$z/examples-tmp
uv run --no-sync pytest examples -q -n 2 --testence-headless --basetemp=$z/parallel-tmp
uv run --no-sync pytest -q --basetemp=$z/full-tmp
```

* Focused 77 passed in 46.69 s. Format, lint and types passed.
* SPA diagnostic, 20 iterations. Median engine fill 6.21 ms, fast fill
  5.13 ms, Actions fill 8.51 ms, fast Actions fill 8.00 ms. Mutation
  response 35.78 ms, 750 ms settle 765.27 ms. This single diagnostic
  establishes no performance improvement.
* Serial examples 5 passed and 1 skipped in 8.11 s. Two-worker examples
  5 passed and 1 skipped in 5.86 s.
* Full suite 2198 passed, 4 skipped, 1 warning in 1058.34 s. The
  parameter-ID warning came from test_secret_outside_values.py.
* Local logs in `$z` named `focused.log`, `format.log`, `lint.log`,
  `types.log`, `spa.log`, `examples.log`, `parallel.log`, `full.log`.
  Process times in `gates.txt`.
