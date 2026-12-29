# S8-165 and S8-166 · Proving cancellation and batching editor checks

2026-12-21, Windows 11, Python 3.13.11, Node 22.22.0, Playwright
1.62.0, headless Chromium. NextDish app `04f436f9`, local tests
`codex/nextdish-testence-local` at `66e5ad50`, Testence `41df558`.
All measurements ran sequentially under variable host load. The local
probe mounts the real Vue editor with synthetic HTTP and WebSocket
responses. It provides no live authentication, persistence or Testence
assurance result.

## S8-165 · Disappearance needs a prior observation

NextDish `tests_e2e/testence/specs/banquet-confirm.md` declares
`banquets.ru.core-459` with 55 required checks, 33 UI. Validated digest
`sha256:ad54939795e97045fe66c7056acf8897d4f6f93a7e12b7b8b52e5f2bd43ab313`.
The browser path is in `test_banquet_template.py` and `banquet_confirm.py`.
After cancellation the original assignments and instruction must remain.
After actual deletion both browsers must show 6770 ₽ and ten assignments
must remain. Only confirmed revocation should cut off guest access.

In `src/testence/dsl/steps.py`, neither `expect_hidden` nor `expect_count`
accepts `claim_id` and `assertion_id`. The current helper waits for hidden
then binds a fresh zero count to each of `cancel.closed`, `access.closed`
and `delete.gone`. For `dialog[open]` this proves closure. A closed
dialog may still exist. A removed row needs the original row selector.
A future binding must distinguish hidden from zero matches and require
a prior visible target for transitions in the same browser, scenario
instance and variant before the action. Reject an initially absent
target, a different row, a hidden retained row for removal, or a prior
observation from another variant. Preserve independent database reads.

The standalone `stand/probe_confirm.py` probe took 2.44 s. Both
cancellations sent no mutation. The confirmations sent one POST and
one DELETE respectively. All eight hidden warning controls were caught.
Shared visibility logic lives in `stand/banquet_warning.py`.
`stand/check_banquet_confirm.py` adds ten harness checks.

## S8-166 · Time to check four editor scenarios

`stand/probe_editor.py` runs the conflict, tab, selection and confirmation
probes in order. Separate mode builds and launches once per scenario.
Batched mode builds and launches once per process. Each trial uses a
fresh context and checks storage and cookie markers. Real guest sessions
still use a separate browser. `stand/check_probe_editor.py` adds nine
checks for coverage and result handling.

[editor_series.py](editor_series.py) starts four fresh subprocesses and
compares ordered variant records and 16 sampled conflict warning lines.
Each process reported 22 distinct trials, zero execution errors and
seven [map_open failures](gestures.md) for CORE-458. All reached CORE-459.
The processes and the series returned 1 to keep the product failure visible.

| Order | Builds and launches | Internal seconds | Process seconds |
| --- | ---: | ---: | ---: |
| A | 4 | 20.294 | 20.775 |
| B | 1 | 17.267 | 17.782 |
| B | 1 | 16.818 | 17.233 |
| A | 4 | 20.388 | 20.795 |

Total subprocess time fell from 41.570 to 35.015 s (15.77%). Both
pairs improved (14.41% and 17.13%). Internal time fell from 40.682
to 34.085 s (16.22%). These four samples compare local authoring
commands. Production suite savings remain unknown. Before extending
reuse to live trials check role changes, revocation and handler isolation.

## Commands and local evidence

Use the [local setup](author.md) from NextDish `tests_e2e/testence`
including `$tv`, `$app`, `$audit`, `$checks` and the collection environment.
Use fresh temporary and receipt paths on repetition. The individual
editor commands below show the two modes measured by the series.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv testence plan validate specs/banquet-confirm.md --json
uv run --no-project --python $tv python -m stand.probe_confirm
uv run --no-project --python $tv python -m stand.probe_editor --separate
uv run --no-project --python $tv python -m stand.probe_editor
uv run --no-project --python $tv python -c "import runpy;runpy.run_path('$audit/editor_series.py',run_name='__main__')" "$z/series165" *> "$z/series165.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-165 *> "$z/collect165.log"
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-165 --tb=short *> "$z/harness-165.log"
```

Local receipts in `$z` include `confirm165b-validate.json`, `probe459.log`,
`series165.log`, `series165/editor-1.json` through `editor-4.json` and the
corresponding stderr logs. `collect165.log` records 140 tests collected
in 6.13 s. `harness-165.log` records 901 checks passed in 8.83 s.

## S8-165 follow-up at NextDish `541a4c49`

In `stand/probe_confirm.py`, clone the real revocation panel under a
closed dialog before cancelling. The old selector scoped to an open
dialog missed the retained panel. Use the open dialog for the prompt
and count the panel across the document for absence. The control checks
one hidden match and then zero after disposing of the copy. The report
label for `cancel.closed` now describes closure only. The plan is unchanged.

The observer in `banquet_confirm.py` also missed writes to the collection
root. Two of four new `stand/check_banquet_confirm.py` tests failed for
POST to `/api/banquets` and `/api/banquets?staff=1`. Require an exact
collection path or a slash boundary after removing the query string.
Keep unrelated paths out and record writes beyond the current document.

Run the following before and after the change, with fresh paths.
For the original failure use the new controls with the old application
test helper at `66e5ad50` and use `test.SECTION` in the clone step
because that revision has no separate `test.OPEN_SECTION` constant.
The current control waits for the match.
The first reproduction used an immediate count and visibility check.

```powershell
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider stand/check_banquet_confirm.py -q --basetemp=.local/tmp/nd058-before-167 --tb=short
uv run --no-project --python $tv python -m stand.probe_confirm
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-167 --tb=short
uv run --no-project --python $tv python -m stand.probe_editor 1> "$z/editor167.json" 2> "$z/editor167.log"
```

Local receipts in `$z` include `before167.log` (2 failed, 12 passed),
`before167-stand.log` (missed stale confirmation), `after167.log` (14 passed
in 0.26 s, temp suffix `after-167`), `after167-stand.log` (2.80 s)
and `harness-167.log` (905 passed in 9.55 s). The editor process returned
1 with 16.762 s internal time. Its ordered results matched
`series165/editor-2.json` exactly, including all seven failures.

## Pending live proof

The last live run `nd058-256` covered other cases. Docker failed to mount
a layer during 257. When the isolated stand is available, follow
[CORE-458](gestures.md) with these fresh IDs. Review the 33 UI bindings,
guest update after cancellation, revocation and database state. Only
`access.visible` should fail additionally under the control. Check residue
after each run and verify the original result returns on recovery.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-267 -Cases confirm -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-267 specs/banquet-confirm.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-267 confirm
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-268 -Cases confirm -Reuse 0 -Reads 1 -Control clipped-revoke-warning
uv run --no-project --python $app python -m stand.banquet_residue nd058-268 confirm
uv run --no-project --python $tv python stand/compare.py runs/nd058-267 runs/nd058-268 --control-delta clipped-revoke-warning
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-269 -Cases confirm -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-269 confirm
```
