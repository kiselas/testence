# S8-213 · Scanner input, teardown and setup time

23 December 2026. Windows RU, Chromium 151.0.7922.34 headless, Playwright
1.62.0, one worker. Testence c34855f, NextDish application 04f436f9,
frontend tree da400a5d, tests 57a02a3b on codex/nextdish-testence-local.
See tests_e2e/testence/LOYALTY.md for environment, pinned QR dependency,
stand startup, exact replay and comparison commands. No CI or release.

## What the UI proves

CORE-296 uses a real operator login. The touch viewport is 820 × 1180.
An ephemeral HTTPS bridge only forwards to the loopback stand. A canvas
video track supplies the QR after the scanner plays blank video.
The normal decoder, tenant lookup and member detail view run unchanged.
After clearing each selection, search by 12 digits, then deny video and
choose a PNG in the file chooser. Check the three paths, scoped IDs,
balance, ledger, events and absence of confirmation intents. Each read
opens a new read-only transaction. Inputs are synthetic. No physical
camera, INTL stand or hosted environment was exercised.

The separate Chromium probe grants camera permission only to an ephemeral
browser launched with a file device, then denies it. Two immediate reads
raced the permission transition. Wait for the browser to report denied
before tapping. Plan replay simulates the device boundary and reports
separate assertions for the warning and track state. The browser probe
does not add a case to the count.

## Measurements

Two successive local samples. Each opens seven independent HTTPS services
with an initial database snapshot. Each service takes three additional
fresh snapshots before shutdown. Medians in milliseconds.

| Sample | Launch and first snapshot | Fresh read | Shutdown |
| --- | ---: | ---: | ---: |
| Inline probe | 756.70 | 8.02 | 103.86 |
| Checked-in probe | 777.75 | 10.52 | 104.16 |

The second sample ranges are 699.72–1030.64, 6.01–21.86 and 89.18–156.04.
Time includes the application interpreter, imports, database connection,
certificate generation and IPC. No attribution to TLS alone. Test overlap
with browser startup, preserving a private key, port and process per case.
Require cleanup on early failure, identical assertion results and at least
300 ms saved per case across five pairs. No speedup claimed yet.

Readiness took 59.033 s for 87 plans and 156 cases. 115 mapped HTTP
probes consumed 2.425 s and 1799 outside individual mappings consumed
55.009 s. Dependency classification remains open from S8-212.

## Control and handoff

The first two attempts, nd058-366 and 367, stopped on a scalar verify
argument and an unprefixed CDP certificate error name. 368 verified.
369 detected a live track but stopped at observation 10. Added an
explicit soft assertion group and restarted the comparison with fresh IDs.
Actions still fail hard. No retry, product changes or reduced claims.

| nd058 | pytest seconds | UI passed | Custom passed | Assurance |
| --- | ---: | ---: | ---: | --- |
| 370 | 6.33 | 12 | 7 | verified |
| 371 | 6.06 | 12 | 6 | violated |
| 372 | 6.44 | 12 | 7 | verified |

The scanner-live-track control kept the real canvas track running until
after loyalty.ru.core-296.stopped. Only this assertion changed. All 19
observations reached in each run, no integrity errors. The isolated
Chromium probe passed on the final version. Last run 372. 1533 harness
checks passed and pytest collected 156 browser cases. This is a focused
live comparison. No full 156-case execution.

From tests_e2e/testence with the LOYALTY.md environment and live stand,
use a new readiness folder on repetition. Keep outputs private.

```powershell
$fw='D:/Projects/testence-s873'
$dir="$fw/docs/audits/2026-12-23/loyalty"
uv run --no-project --python $tv python registry.py --prepare .local/nd058-213-readiness --read-only
$env:PYTHONPATH="$pwd;$env:PYTHONPATH"
uv run --no-project --python $tv python "$dir/costs.py" .local/nd058-213-readiness
uv run --no-project --python $tv python "$dir/bridge.py"
```

Local receipts in Testence outputs/s8155-20261221/ include bridge213.log,
bridge213b.log, cycle-370.json, camera-probe-final.log, harness-213.log,
collect213.log and doc213.log. NextDish holds runs/nd058-370 through 372,
.local/nd058-N-inspect.json and .local/nd058-213-readiness. Services
stopped at 00:38 local time. Rebuild only the isolated stand for CORE-297.
Use a separate mutable guest for spend approval. Keep the scanner fixture
unchanged. For scanner keyboard and delayed cleanup, see CORE-316.

Testence changed the audit, journal, queue and roadmaps only.
From the Testence worktree with a fresh temp directory run

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/s8155-20261221/pytest-doc213 --tb=short
```
