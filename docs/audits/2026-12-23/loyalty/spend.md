# S8-214–216 · Two sessions, overlapping startup and report readers

23 December 2026. NextDish application 04f436f9, frontend tree da400a5d,
tests moved from 57a02a3b to db570515 on codex/nextdish-testence-local.
Windows RU, Chromium 151.0.7922.34, Playwright 1.62.0, Testence 6688dfb,
one worker, isolated loopback services. Application code and CI unchanged.
NextDish tests_e2e/testence/LOYALTY.md contains exact PlanSpec, replay,
control and comparison commands. See README.md for CORE-266.

## S8-214 · Operator and guest

CORE-297 uses two real browser contexts. A guest without pre-existing
credentials enrolls on the 390 × 844 mobile menu. On attempt 374 the
desktop loyalty action was absent on mobile. Select the explicit More
menu path for this device. The guest leaves the card before the operator
requests 7 of the initial 15 points against a 123.45 RUB check. The guest
reopens the card from the mobile menu and approves the exact terms.
Transfer the visible eight digits without recording the code. Require
a single one_time_pin debit and both histories after reload. Five
independent database reads cover initial, pending, approved, consumed
and persisted states. The session helper restores the operator even
when a guest step fails. A shared Actions instance keeps step numbers
unique. The current report does not structurally bind browser roles.
The next adversarial test should use identical amounts and selectors
in the wrong context and demand a role-specific failure.

| nd058 | pytest seconds | UI passed | Custom passed | Unique steps | Assurance |
| --- | ---: | ---: | ---: | ---: | --- |
| 375 | 9.86 | 19 | 10 | 87 | verified |
| 376 | 19.54 | 18 | 10 | 88 | violated |
| 377 | 9.72 | 19 | 10 | 87 | verified |

The spend-amount control changed 123.45 to 123.46 only in the reloaded
guest history. All 29 assertions reached, only loyalty.ru.core-297.guest.amount
failed, step s70 took 10018.20 ms. No integrity failures. No signs of
codes near known labels in text receipts. This check is not a general
privacy guarantee. A completion signal must handle delayed valid updates
before reducing mismatch latency. Keep normal polling for now.

CORE-314 (378) verified all 14 in 4.57 s. In 379 CORE-295 reached all 32
in 4.89 s. The only violation remains missing mandatory consents before
requesting a code. An aggregate read after cleanup confirmed five new
accounts disabled with session version 2. Three cards had a single linked
debit each and balance 8. Two had no debits and balance 15. No physical
device, external messages, INTL or live payment service. CORE-298 remains
a separate case. Next browser target is CORE-299 with a separate reward.

## S8-215 · Overlap only independent setup

The scanner helper starts a separate process before the operator logs in.
Readiness and a valid initial snapshot are mandatory before proceeding to
the scanner. Each search still reads a new transaction. Both early browser
abort probes preserved the error and exited cleanly. The second probe also
checked port closure and repeated barrier consumption. The file-camera
probe with browser permissions passed.

[overlap.py](overlap.py) uses a fresh browser context for each trial, a
single warm browser and an isolated helper process per sample. Each trial
checks a new key within its block, fills the same form without submitting,
checks the login button and verifies three additional database reads.
Alternate order, include process teardown, exclude browser reset.
Values below are elapsed milliseconds in execution order by pair.

| Block | Serial | Overlap | Median saved |
| --- | --- | --- | ---: |
| 1 | 1069.62, 988.49, 1109.64, 934.92, 968.61, 1217.32 | 760.01, 799.40, 1145.59, 825.70, 758.07, 738.49 | 199.81 |
| 2 | 1170.80, 1067.13, 910.79, 880.85, 891.36, 955.58 | 751.92, 791.70, 851.55, 834.43, 739.83, 732.26 | 187.43 |

11 of 12 pairs faster, 12165.11 → 9728.95 ms aggregate (20.03%),
median paired savings about 200 ms. The 300 ms target remains open.
The 380–382 live series took 4.68 / 8.74 / 4.79 s. The injected failure
took longer than 371. No claim about overall suite speed. Exact equality
of all 57 observations vs 370–372, including plan digest, case, variant,
assertion, claim, oracle, outcome, expected, actual and diff. Only
loyalty.ru.core-296.stopped failed in 381. No cached reads.

Read-only preparation on 88 plans and 157 scenarios took 53.082 s.
118 mapped HTTP checks took 2223.0 ms and 1818 outside mappings took
49436.1 ms. The remaining 616 environment checks took 0.2 ms.
Retain the full inventory until shared dependencies are classified.

## S8-216 · Reader failures and CSV cost

The first harness run failed stand/check_reports.py::test_report_controls
(1559 passed, 1 failed, 4.65 s). uv offline could no longer resolve
openpyxl. A valid CSV produced the same signal as a malformed export.
This could falsely pass three truncated-file controls. Restore the pinned
parser cache and require a positive malformed response. A missing file,
failed process or unknown response must stop the check. Import format
dependencies only inside the selected parser. CSV uses a fresh Python
process with -I -S, reading the actual file with the same strict parser.

[readers.py](readers.py) alternated the original and new reader on four
positive and four wrong-numerator inputs. Both returned identical sections
and metrics for all pairs. Total read time 5227.94 → 900.13 ms (82.78%),
median pair saved 528.21 ms. File generation, link lifetime and download
are outside these timings. Empty temporary offline cache on actual
downloads verified CSV still reads correctly while XLSX and PDF explicitly
report reader unavailability. The normal cache was left intact.

The existing browser downloads for run 383 were read by both versions.
All six metrics matched in all three formats. A single altered pass rate
of 81 instead of 80 was detected in all three copies. Original downloads
still verified. Run 383 verified all 37 assertions in 332.51 s with no
integrity errors. The last expiry wait s49 took 299.9318 s. Three
original expired links were rejected and the owner could still view
the ready exports. Services stopped at 01:04 local time. Revisit S8-106
with independent work during the real expiry window. An interrupted or
lost continuation must never become verified.

## Reproduction and follow-up

Use only the isolated NextDish checkout with the stand variables from
LOYALTY.md. Choose unused run IDs and temporary directories on repeat.
The before directory was copied from 57a02a3b before editing. To repeat,
point readers.py to tests_e2e/testence in a trusted checkout of 57a02a3b
containing report_checks.py and stand/report_reader.py. From the current
NextDish tests_e2e/testence directory run the following commands.

```powershell
$fw='D:/Projects/testence-s873'
$dir="$fw/docs/audits/2026-12-23/loyalty"
$z="$fw/outputs/s8155-20261221"
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py --prepare .local/nd058-214-readiness --read-only
$env:PYTHONPATH="$pwd;$env:PYTHONPATH"
uv run --no-project --python $tv python "$dir/costs.py" .local/nd058-214-readiness
uv run --no-project --python $tv python "$dir/overlap.py"
uv run --no-project --python $tv python "$dir/overlap.py"
uv run --no-project --python $tv --with openpyxl==3.1.5 --with pypdf==7.4.2 python -c "import openpyxl,pypdf;print(openpyxl.__version__,pypdf.__version__)"
uv run --no-project --python $tv python "$dir/readers.py" "$z/reader214-before"
uv run --no-project --python $tv python -m stand.report_controls .local/tmp/nd058-383
```

Stand receipts in NextDish runs/nd058-N/run.jsonl, .local/nd058-N-inspect.json,
.local/nd058-N-replay.log and .local/nd058-214-readiness. Local Testence
receipts in outputs/s8155-20261221/ include cycle-375.json, cycle-380.json,
same214.log, debits214.log, overlap214.log, overlap214b.log, reader214.log,
report-files214.log, cold-read214.log, report-controls214.json, camera214.log,
harness-214.log, harness-214b.log, collect214b.log and doc214.log.
The 1566 harness checks passed in 7.77 s and pytest collected 157 cases in
7.24 s. The separate application environment check_kitchen.py is excluded
from that harness count. No full 157-case browser run.

Testence changes here cover local measurement scripts and documentation.
Run in the Testence worktree with a new basetemp on repeat.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp=outputs/s8155-20261221/pytest-doc214 --tb=short
```
