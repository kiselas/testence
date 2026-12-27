# S8-428 · Retain conflicts observed at wake

Local candidate on `codex/outcome-scopes` after
`19046bdbf9b9228face1c359bcd768edf0c27030`, Windows, 2026-12-27,
Python 3.13.11, Playwright 1.62.0, Node 22.22.0.

## Failure and coverage

[The old signal](outcome-signal.md) retained only the existence of a match.
In a single trusted Save, clear a simultaneous rejection or a hidden twin
after the native wait returns and before confirmation begins. The old
confirmation sees just Saved and can accept it. This is a code path and
an authored reproducer. Browser replay is still pending.

* `src/testence/engine/outcome_snapshot.py` builds both queries from
  the same native selectors in declaration order. The wake arm emits
  nothing while there are no visible targets or duplicates. Otherwise
  it emits a detached span with positional flags. No UI text or test
  labels enter its attributes. A second query still reads the live DOM.
* `src/testence/engine/playwright_cdp.py` keeps the same budget windows.
  For two or more eligible outcomes each wake can veto a pass.
  A lone signal cannot select the outcome. Empty confirmation requires
  a new signal. Traces still poll complete snapshots. Explicit positions,
  complex CSS and unsupported scopes retain the prior path.
* `tests/test_outcome_snapshot.py` adds 33 cases. Fourteen remove a
  conflict or duplicate between reads across seven scopes. Expect
  `v0,v2` or `v0,d1` then `v0`, one click, and a failure. Seven replace
  a single success with an error. One clears the first confirmation.
  Eight inject malformed or missing flags with a 499 ms budget.
  Three preserve the conflict through expiry, timeout or page closure.

SwarmLift review 36 identified lost diagnostics on expiry or failed
confirmation. Added checks there and retained the Playwright exception
as the cause. Kept successive single states distinct, consistent with
`test_two_successive_screens_are_not_simultaneous`. A duplicate in a
sample remains ambiguous even during redraw. Transients wholly between
samples can still escape. The new query adds work per native poll.
Measure this cost before making a speed claim.

## Executed from D:/Projects/testence-s873

During test authoring mypy requested types for two captured lists.
After annotating them Ruff checked formatting and lint on 514 files,
mypy passed on 155 + 3, Node parsed the substituted selector SHA-256
`922da04be0cbfe4a2c314db84e9742ff6b31db37c1f89a0ec0180f7d3779e559`.
No background pytest or Chromium on the primary laptop. No current
run ID, verified assurance, NextDish measurement, CI or release.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$files=@('src/testence/engine/playwright_cdp.py','tests/test_outcome_snapshot.py','src/testence/engine/outcome_snapshot.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,hashlib
sys.path.insert(0,str(Path('src').resolve()))
from testence.engine import outcome_snapshot
from testence.engine.playwright_cdp import PlaywrightCdpEngine
js=outcome_snapshot.SELECTOR.replace("__CURRENT_FINGERPRINT__",PlaywrightCdpEngine._CURRENT_FINGERPRINT)
subprocess.run(["node","--check","-"],input=js.encode(),check=True)
print(hashlib.sha256(js.encode()).hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next serial proof on a lab host

Run the new transition cases against the archived engine first.
Expect 14 missed failures. Inspect each mismatch before continuing.
Use identical browsers within each pair. Require all candidate controls,
all seeded faults caught, matching bindings, fresh persistence checks,
and 192 completed writes per healthy four-worker run. Compare paired
p50/p95 of signals, strict reads, complete waits and end-to-end times.
Keep all raw logs under the generated folder. Repeat the focused tests
in separate environments on 1.49 and 1.66.

```powershell
$ErrorActionPreference='Stop'
$fw='D:/Projects/testence-s873'
$z="$fw/outputs/s8155-20261221"
$tv="$fw/.venv/Scripts/python.exe"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-23/collection-guard'
$nd="D:/Projects/ai_rest_gid_nd058"
$suite="$nd/tests_e2e/testence"
$p='docs/audits/2026-12-23/playwright-diagnostics'
$out="$z/s428-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $base="19046bdbf9b9228face1c359bcd768edf0c27030"
    git archive --format=zip --output="$out/base.zip" $base src
    if($LASTEXITCODE){throw 'baseline'}
    Expand-Archive -LiteralPath "$out/base.zip" -DestinationPath "$out/base"
    $env:PYTHONPATH="$out/base/src"
    & $tv -B -m pytest -q --testence-headless tests/test_outcome_snapshot.py::test_bad_signal_cannot_turn_into_success_before_confirmation --basetemp="$out/red" --tb=short *> "$out/red.log"
    if($LASTEXITCODE -ne 1 -or (Select-String -Path "$out/red.log" -Pattern '^E\s+Failed: DID NOT RAISE').Count -ne 14){throw 'inspect red controls'}
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_outcome_snapshot.py tests/test_debug_cycle.py tests/test_state_budget.py tests/test_text_wait_budget.py tests/test_playwright_wait.py tests/test_expect_text.py tests/test_failure_diagnostics.py tests/test_nested_row_fingerprint.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'outcome controls'}
    foreach($scope in "page","frame","mixed","css"){
      foreach($mode in "conflict","tax","lost"){
        & $tv -B bench/outcome_scale.py --out "$out/$scope-$mode" --source src --scope $scope --cases 4 --steps 4 --mode $mode --fast-feedback *> "$out/$scope-$mode.log"
        if($LASTEXITCODE){throw $mode}
      }
    }
    & $tv -B bench/outcome_scale.py --out "$out/css-controls" --source src --scope css --cases 4 --steps 5 --timeline controls *> "$out/controls.log"
    if($LASTEXITCODE){throw 'timeline controls'}
    $i=0
    foreach($arm in "base","new","new","base","new","base","base","new"){
        $i++
        $source=if($arm -eq "base"){"$out/base/src"}else{"$fw/src"}
        $env:PYTHONPATH=$source
        $result="$out/scopes-$i-$arm.json"
        & $tv -B bench/outcome_scopes.py --wait > $result
        if($LASTEXITCODE){throw "scopes $i"}
        $doc=Get-Content $result -Raw|ConvertFrom-Json
        if((Resolve-Path $doc.source).Path -ne (Resolve-Path "$source/testence/__init__.py").Path){throw 'unexpected source'}
        if($doc.operation -ne 'wait_for_outcome'){throw 'wrong operation'}
        foreach($key in 'plain','mixed','within','frame','css','css-mixed','css-frame'){
            if($doc.results.$key.samples_ms.Count -ne 120){throw "samples $key"}
        }
        $env:PYTHONPATH="$fw/src"
        & $tv -B bench/outcome_scale.py --out "$out/css-$i-$arm" --source $source --scope css --cases 8 --steps 24 --fast-feedback --timeline observe *> "$out/css-$i-$arm.log"
        if($LASTEXITCODE){throw "invoice $i"}
        $r=Get-Content "$out/css-$i-$arm/result.json" -Raw|ConvertFrom-Json
        if($r.assurance.verified -ne 8 -or $r.writes -ne 192 -or $r.completed -ne 192){throw "scope $i"}
        if($i -eq 1){$ref=$r}
        foreach($key in "plan","test","assertions","variants","fingerprints"){
            if(!$r.$key -or $r.$key -ne $ref.$key){throw "mismatch $i $key"}
        }
    }
} finally {
    $env:PYTHONPATH=$prev
    $lock.Dispose()
}
```
