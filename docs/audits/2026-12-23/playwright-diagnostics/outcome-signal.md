# S8-427 · Time to first outcome and strict confirmation

Windows, 2026-12-27. Parent `9976747356715438e226fb51a4d95f72a4c7cc41`.
Local candidate on `codex/outcome-scopes`. No release or CI. Offline
reduction of [S8-74](../../2026-12-19/outcome-scopes/README.md) only.
The [run list](../../2026-12-19/outcome-scopes/invoice.json) covers 24
processes at `4648f3b` and `0b48e70`, 4 workers, 4,608 writes. Each row
below pools the four **0b48e70** processes for that scope (768 observations).
Signal measures the delay from the later of click return and DOM update
to host wake. Brackets give medians of the two clock bounds. The gap
is host time to begin confirmation. The scan includes the browser trip.

| Scope | Signal p50 bounds, ms | Gap p50, ms | Scan p50 / p95, ms | Second probe |
|---|---:|---:|---:|---:|
| Test IDs | 15.14–18.58 | 0.0061 | 2.92 / 4.40 | 94 |
| Role and IDs | 14.92–18.46 | 0.0067 | 3.43 / 5.04 | 104 |
| Frame | 9.30–12.99 | 0.0070 | 4.87 / 6.73 | 117 |

The signal includes driver polling and scheduling. There is no estimate
here of how much selector work can be removed or of a NextDish saving.
The host gap does not bound the interval between DOM samples.

`src/testence/engine/playwright_cdp.py` now applies the existing
`visible_only` to each resolved outcome at wake and for the six-ID precheck.
The installed Python binding serializes the filter as `>> visible=true`.
Older bindings and wrappers keep `:scope:visible`. Keep the second element
of the original locator as a separate arm even for two hidden nodes.
No timeout, interaction, expected value or independent read changed.
`tests/test_outcome_snapshot.py` adds 15 controls across live hidden/
visible transitions, twins, position before visibility and a conflict
appearing after wake. `bench/outcome_scopes.py --wait` measures the full
wait on an already changed screen. Default still measures confirmation.

SwarmLift review 34 checked the text and flagged a transient conflict
at wake which can vanish before confirmation. Track that sample next.
Avoid a blanket sleep after an empty scan, which would delay the next
observation. No observed failure on this revision yet. Static checks
passed (514 files formatted and linted, mypy 155 + 3). Local background
browser and pytest jobs are disabled. No current speed or assurance claim.

## Executed from D:/Projects/testence-s873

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
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import math,statistics
root=Path('D:/Projects/testence/outputs/s873-20261219')
receipt=json.loads(Path('docs/audits/2026-12-19/outcome-scopes/invoice.json').read_text())
groups=collections.defaultdict(list)
for name,scope,arm,*_ in receipt['runs']:
    path=root/name.removeprefix('invoice-')
    r=json.loads((path/'result.json').read_text())
    t=json.loads((path/'timeline.json').read_text())
    assert r['id']==name and r['assurance']['verified']==8 and r['writes']==r['completed']==192
    assert len(t['rows'])==t['observations']==192 and len({x['worker'] for x in t['rows']})==4
    assert {(x['number'],x['revision']) for x in t['rows']}=={(n,i) for n in range(8) for i in range(1,25)}
    groups[scope,arm].extend(t['rows'])
for key,rows in groups.items():
    def stats(values):
        assert all(math.isfinite(x) and x>=0 for x in values)
        return tuple(round(x,4) for x in (statistics.median(values),sorted(values)[math.ceil(.95*len(values))-1],max(values)))
    print(key,len(rows),collections.Counter(x['probe_calls'] for x in rows))
    print('signal low/high, gap, scan',*[stats([x['signal_ms'][i] for x in rows]) for i in range(2)],
          *[stats([x[k] for x in rows]) for k in ('to_scan_ms','scan_ms')])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/engine/playwright_cdp.py','tests/test_outcome_snapshot.py','bench/outcome_scopes.py')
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
```

## Next serial proof on a lab host

Use the same interpreter and Chromium for both arms. Check the compatibility
suite separately on 1.49, 1.62, 1.66. Require identical plans and bindings,
one click, every seeded fault blocked and fresh storage reads. Compare
adjacent paired p50/p95 for wait, signal, scan and total process time.
Retain all outliers and logs in the unique output folder.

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
$out="$z/s427-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $base="9976747356715438e226fb51a4d95f72a4c7cc41"
    git archive --format=zip --output="$out/base.zip" $base src
    if($LASTEXITCODE){throw 'baseline'}
    Expand-Archive -LiteralPath "$out/base.zip" -DestinationPath "$out/base"
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_outcome_snapshot.py tests/test_debug_cycle.py tests/test_playwright_wait.py tests/test_expect_text.py tests/test_failure_diagnostics.py tests/test_nested_row_fingerprint.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
    if($LASTEXITCODE){throw 'outcome controls'}
    foreach($mode in "conflict","tax","lost"){
        & $tv -B bench/outcome_scale.py --out "$out/css-$mode" --source src --scope css --cases 4 --steps 4 --mode $mode --fast-feedback *> "$out/$mode.log"
        if($LASTEXITCODE){throw $mode}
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
