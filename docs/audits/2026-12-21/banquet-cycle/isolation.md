# S8-169 · Observe the whole transition between forms

21 December 2026. Windows 11, Python 3.13.11, Playwright 1.62.0, Node
22.22.0, headless Chromium, single worker. NextDish app `04f436f9`,
test branch `codex/nextdish-testence-local` at `4172bd47`. Testence
`13b048a` plus the [listener changes](listeners.md) for the final series.

## Live scenario and measurement boundary

NextDish `tests_e2e/testence/specs/banquet-isolation.md` declares
`banquets.ru.core-461`, 31 required checks, 23 UI. Final digest
`sha256:ebc14d6c86003703a58904c99202d4fe74117fbc140902fc6c38616786c89c7f`.
The actual test in `test_banquet_template.py` creates a template, document
and six tables through the UI. `banquet_conflict.py` shares the delayed
command path between CORE-456 and CORE-461. The new case holds the
manager's original terms request for a 1234 ₽ discount. The peer tab
increases one quantity to 81 through its own button. Deliver the original
request and verify the 409, command identity and both forms. The final
PostgreSQL check expects revision 3 with just the setup and delta receipts,
six unchanged tables, 16895 ₽ and no discount. No retries.

`banquet_isolation.py` verifies that the terms message is legible in
the original dialog. It starts observing before clicking table settings,
then requires the same open settings dialog through the guest count,
name and enabled save button. The observer retains alert and text matches
inside that dialog and disconnects in a finally block. This checks DOM
mutations over a bounded interval. It does not detect every possible
paint artifact or future changes after the check.

## Synthetic controls

`stand/probe_editor.mjs`, `stand/probe_conflict.py`, `stand/probe_first.py`
and `stand/probe_isolation.py` build and serve the real list and editor
in memory. The initial local probe blocked the missing celebration
background. The combined Vite entry now inlines that application asset.
The probe executes the same UI functions from template creation to
settings. Anonymous synthetic fixtures replace login, HTTP and WebSocket
responses, including the peer change and rejection. There is no live
concurrency, authentication, API, database or replay assurance result.

The first action audit hit an absent `actions` key. Seven UI bindings
had no explicit predecessor action. All 23 now have ordered constraints.
[rehearsal.py](rehearsal.py) reports missing actions explicitly.
[isolation.py](isolation.py) removes the settings click from copies
of the event streams. This must break exactly `settings`, `name`,
`count` and `enabled`. Each pass also inserts an unrelated alert inside
the form, the terms text without a role, a transient message and an alert
outside the dialog separately. Only the outside message is ignored.

| Trial at 1280×844 and 390×844 | Seconds excluding build | Final alert count per width | Transient leaks observed |
| --- | ---: | ---: | ---: |
| Original | 4.719 | 0 | 0 |
| Inject message for a paint interval | 4.907 | 0 | 2 |
| Fresh recovery | 4.731 | 0 | 0 |

All six trials reached all 23 UI bindings. A final zero count missed both
injected messages. Reuse this pattern for a bounded Testence observation
with explicit start and end, a required target and cleanup on interruption.

## Local reproduction

Use [the environment and variables](author.md) from the NextDish suite.
Allocate new temporary paths on repetition.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv testence plan validate specs/banquet-isolation.md --json
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m stand.probe_isolation
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/isolation.py',run_name='__main__')" *> "$z/isolation169b.log"
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-169 --tb=short *> "$z/harness-169.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-169 *> "$z/collect169.log"
uv run --no-project --python $tv python -m stand.probe_editor 1> "$z/editor169.json" 2> "$z/editor169.log"
```

Local receipts in `$z` include `probe461-i.log` (unexpected asset),
`probe461-b.log` (5.610 s), `isolation169.log` (first action audit),
`isolation-b-validate.json` and `isolation169b.log` (final series).
The first isolated harness import resolved another `banquet_service`
module. Removed the ambiguous import. The 15 new
`stand/check_banquet_isolation.py` checks passed in 0.21 s
(`harness-169b.log`), 946 total in 9.11 s (`harness-169.log`).
`collect169.log` recorded 142 collected in 6.68 s. `editor169.json`
and `editor169.log` recorded 16.696 s and exit 1 with the same 22 outcomes
as [the previous group](editor.md), including seven CORE-458 violations.

## Live follow-up

Docker unavailable since the failed setup for 257. Last live run 256
was unrelated. After CORE-460 check these fresh IDs. Only `isolation`
should change under the control. Verify recovery and cleanup each time.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-273 -Cases isolation -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-273 specs/banquet-isolation.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-273 isolation
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-274 -Cases isolation -Reuse 0 -Reads 1 -Control leaked-terms-error
uv run --no-project --python $app python -m stand.banquet_residue nd058-274 isolation
uv run --no-project --python $tv python stand/compare.py runs/nd058-273 runs/nd058-274 --control-delta leaked-terms-error
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-275 -Cases isolation -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-275 isolation
```
