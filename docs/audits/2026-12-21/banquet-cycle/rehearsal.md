# S8-167 and S8-168 · Rehearse the same UI steps in Testence

21 December 2026. NextDish `codex/nextdish-testence-local` at `7c73d42a`,
application `04f436f9`, Testence `c686768` plus this audit. Windows 11,
Python 3.13.11, Node 22.22.0, Playwright 1.62.0, headless Chromium and
a single worker. Use [the same local setup](author.md) and fresh output
paths for reproduction. Docker remained unavailable. The last live
run `nd058-256` covered other scenarios.

## What the local command covers

NextDish `tests_e2e/testence/specs/banquet-first.md` declares
`banquets.ru.core-460`. Its 32 required checks include 23 UI checks.
The validated plan digest was
`sha256:317bf153e95aed365087fbcf0d3c99d9dd8d3bfe1475aaa87abd74c346f72466`.
The actual test in `test_banquet_template.py` calls `banquet_first.py`.
A manager with no templates starts creating a banquet, cancels template
creation, then saves an inactive template with one dish. When only
inactive templates exist the explanation changes. Save a different
active template and check that only its exact ID is offered and selected.
This case ends at the returned form. CORE-442 submits the banquet.

`stand/probe_first.py` mounts the real Vue list through
`stand/probe_editor.mjs` and the in-memory builder in `stand/probe_conflict.py`.
The synthetic transport supplies a catalogue, saves the two UI payloads
and returns them in reverse order. Both widths run the same `begin` and
`save` functions as the live test. Testence Actions, the plan, Chromium
and a deferred EvidenceWriter are real. The probe goes directly to the
list, bypassing login and dashboard navigation. No real API read, server
write, PostgreSQL snapshot or live session was proved. The three
submission guards run locally. The six remaining checks cover four
fresh SQL snapshots, the peer process and the selection against the real
saved ID. The synthetic events stay in memory and give no assurance credit.

At both the cancelled and inactive prompts the control inserts a hidden
form, a hidden button with an accessible label, an input submit control,
invisible explanatory text and fully clipped explanatory text, separately.
Checking opacity and dimensions initially missed `clip-path:inset(100%)`
at 1280 px. `stand/banquet_warning.py` now samples three points per text
line inside the panel as well as checking visibility and bounds. Two
further controls change only the selected ID and offer the inactive
option. The probe verified recovery after these changes. Sampling
does not establish pixel-perfect visibility or screen reader behavior.

The probe compares each UI outcome, ID, claim, method, target and
expected text with the plan. [rehearsal.py](rehearsal.py) also checks
the order and boundaries of required actions using the framework's
internal policy functions. In copied synthetic events, removing the
second save broke exactly `active.saved`, `return.form`, `return.picker`
and `return.submit`. Relabeling the picker proof as API or changing its
outcome to failed was rejected independently. Consider exposing these
diagnostics as an authoring command. Keep live execution, all remaining
checks, integrity review and assurance evaluation mandatory.

## Engine lifetime comparison

Each sequential pair used the same in-memory Vite build. One Python
process ran the four groups. Timings include engine lifecycle, the
two UI paths, isolated markers and all checks, excluding the build.
Reset mode calls `engine.reset_session()` before the second width.
Both modes require clean cookies and absent local and session storage
markers before setting and reading back new markers.

| Order | Engine per width | Seconds | UI checks | DOM controls |
| --- | --- | ---: | ---: | ---: |
| 1 | Fresh | 4.795 | 46 | 24 |
| 2 | Reset | 3.695 | 46 | 24 |
| 3 | Reset | 3.725 | 46 | 24 |
| 4 | Fresh | 4.868 | 46 | 24 |

The two totals were 9.663 and 7.420 s, a 23.21% reduction. The pair
reductions were 22.94% and 23.48%. Keep reset for this local probe.
The small sample under variable host load cannot predict a full-suite
speedup. Verify privileges, subscriptions and access revocation before
extending reuse to authenticated role changes.

## Reproduction and evidence

From the suite directory, with `$tv`, `$app`, `$checks` and `$audit` from
[the setup](author.md), use the following commands. The comparison
runs both engine modes. The older editor probe still exits 1.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv testence plan validate specs/banquet-first.md --json
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m stand.probe_first
uv run --no-project --python $tv python -c "import runpy;runpy.run_path('$audit/rehearsal.py',run_name='__main__')" *> "$z/rehearsal168.log"
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-168 --tb=short *> "$z/harness-168.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-168 *> "$z/collect168.log"
uv run --no-project --python $tv python -m stand.probe_editor 1> "$z/editor168.json" 2> "$z/editor168.log"
```

Local receipts in `$z` include `first-validate.json`, `probe460-clip.log`
(missed clipped guidance), `probe460-iii.log` (4.537 s including build),
`rehearsal168.log`, `collect168.log` (141 collected in 6.02 s) and
`harness-168.log` (931 passed in 8.97 s). The 26 new checks in
`stand/check_banquet_first.py` cover mutations, cleanup, wrong assignment,
ownership, document names and versions. `editor168.json` and
`editor168.log` record 16.928 s and exit 1. All 22 ordered outcomes
matched [the earlier group](editor.md), including seven CORE-458
violations and no execution errors.

## Pending live checks

After CORE-459 use fresh IDs, inspect the UI and all 32 assertions,
check residue after each run and verify the original result returns.
The only additional violation under control should be `return.selection`.
The selected option text stays unchanged.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-270 -Cases first -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-270 specs/banquet-first.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-270 first
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-271 -Cases first -Reuse 0 -Reads 1 -Control wrong-template-id
uv run --no-project --python $app python -m stand.banquet_residue nd058-271 first
uv run --no-project --python $tv python stand/compare.py runs/nd058-270 runs/nd058-271 --control-delta wrong-template-id
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-272 -Cases first -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-272 first
```
