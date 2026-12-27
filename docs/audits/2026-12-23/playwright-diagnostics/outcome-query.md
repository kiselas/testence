# S8-429 · Build the two live outcome selectors together

Parent `9c4d4c97c3b37d002cccba5c1cf73e61186cc50c` on
`codex/outcome-scopes`. Windows, 2026-12-27, Python 3.13.11, Playwright
1.62.0. [Wake conflicts](wake-conflict.md) remain a veto. Each
successful wake still requires a separate fresh confirmation.

## Change and limits

* `src/testence/engine/outcome_snapshot.py` prepares the common
  locator arms once and creates two different selectors via Playwright
  `or_`. A trace requires only the confirmation selector. The immutable
  Query holds declarations and locators. Each read resolves them anew.
* `src/testence/engine/playwright_cdp.py` limits reuse to one wait,
  checks scope identity and ordered bindings and honors deferred render
  probes. A replacement iframe under the same live FrameLocator is valid.
  A change to the active scope or declaration fails the observation.
  There is no cross-action cache. Unsupported shapes keep their own path.
* `tests/test_outcome_snapshot.py` adds 22 cases. Seven check construction
  count and both browser reads. Two replace the iframe between readings.
  Twelve change the target, order or scope during a signal, scan, late
  return or timeout. One exercises the tracing poll after an empty result.

SwarmLift review 37 flagged stale attribution on deadline expiry. Added
scope and binding checks on late and interrupted paths. A normal open
page already sets `_scope = _page`. No silent rebinding on scope changes.

## Archived selector analysis

63 synthetic trace ZIPs, 126 recorded confirmations, two distinct shapes
in nested frames. All reconstructed confirmation selectors matched the
archives byte for byte. The archives contain no native wake. We compared
its generated selector with a separately built one, varying only the
terminal marker. Digest of the 126 wake/confirmation pairs with LF separators
`4e42451d874eedac23de138fe12f0ef1b27ef8e1cccddcf9feb5c70d84be3190`.

Each batch below processes all 126 in memory, using real Python Playwright
locator constructors and an inert frame, without opening a browser.
A reconstructs separate builds. B uses shared arms including three binding
checks. The early two-check draft measured 41.3% median savings. Final run:

| Pair | Order | A ms | B ms | Saved |
|---|---|---:|---:|---:|
| 1 | AB | 25.922 | 14.540 | 43.91% |
| 2 | BA | 24.995 | 12.628 | 49.48% |
| 3 | BA | 26.234 | 14.478 | 44.81% |
| 4 | AB | 23.903 | 14.919 | 37.59% |

Median paired saving **44.36%** in assembly, **0.092 ms** per pair.
Only two shapes, short batches, no CDP or renderer timing. These measurements
do not establish a suite or NextDish speedup. The benchmark uses binding
internals only to reconstruct archived selectors offline.

Ruff passed on 514 files. Mypy passed on 155 + 3. No new pytest or Chromium
run ID, verified assurance or release. Background tests are disabled here.
No observed browser failure for this revision yet.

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
from zipfile import ZipFile
import statistics,time,gc,hashlib
from types import SimpleNamespace
from playwright._impl._locator import FrameLocator as NativeFrame
from playwright.sync_api import FrameLocator
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine import Target, outcome_snapshot as s
from testence.engine.playwright_cdp import PlaywrightCdpEngine
paths=sorted(f for f in z.glob("pytest-full*/test_trace_nested_frame_keeps_0/trace.zip")
             if 'pytest-full155'<=f.parents[1].name<='pytest-full365')
panel=Target("role","region",name="Order")
pairs=[{"saved":Target("text","Saved",within=panel),"rejected":Target("text","Rejected",within=panel)},
       {"label":Target("label","Order number",within=panel),"placeholder":Target("placeholder","ID",within=panel)}]
items=[]
for path in paths:
    with ZipFile(path) as trace:
        rows=[json.loads(line) for line in trace.read("trace.trace").splitlines()]
    calls=[r for r in rows if r["type"]=="before" and r["method"]=="getAttribute" and r["params"].get("name")=="data-scan"]
    values={r["callId"]:r["result"]["value"] for r in rows if r["type"]=="after" and r["callId"] in {c["callId"] for c in calls}}
    assert [values[c['callId']] for c in calls]==['v0','v0,v1']
    items.extend((o,c['params']['selector']) for o,c in zip(pairs,calls,strict=True))
print(len(paths),len(items),len(set(k for _,k in items)))
assert len(items)==126
# Reconstruct the two original selectors in memory. No loop, dispatcher or CDP.
stub=SimpleNamespace(_loop=None,_connection=SimpleNamespace(_dispatcher_fiber=None))
scope=FrameLocator(NativeFrame(stub,"iframe >> internal:control=enter-frame >> iframe"))
engine=PlaywrightCdpEngine()
engine._scope=scope
def previous(o):
    def build(token):
        arms=s._arms(scope,[engine._locate(t) for t in o.values()])
        return arms.or_(scope.locator('testence_scan='+token))
    return build("wake")._impl_obj._selector,build("end")._impl_obj._selector
def current(o):
    pair=s.prepare(scope,o,engine._locate,signal=True)
    pair.validate(scope,o)
    pair.validate(scope,o)
    pair.validate(scope,o)
    return pair.signal._impl_obj._selector,pair.confirmation._impl_obj._selector
digest=hashlib.sha256()
for o,selector in items:
    wake,confirm=current(o)
    assert (wake,confirm)==previous(o)
    assert confirm==selector and wake==selector.removesuffix('end"')+'wake"'
    digest.update((wake+'\n'+confirm+'\n').encode())
print(digest.hexdigest())
results=[]
for fn in [previous,current,current,previous,current,previous,previous,current]:
    gc.collect()
    start=time.perf_counter_ns()
    for o,_ in items:
        fn(o)
    results.append((time.perf_counter_ns()-start)/1e6)
print("126 pairs ms",*[round(t,3) for t in results])
savings=[]
for i in range(0,8,2):
    a,b=results[i:i+2]
    if i in (2,4): a,b=b,a
    savings.append(100*(1-b/a))
print('paired median %',round(statistics.median(savings),2),[round(x,2) for x in savings])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next serial proof on a lab host

Compare total wait and end-to-end times including selector setup. Keep
the complete synthetic fault controls and identical assertion bindings.
Do not infer time saved from the confirmation phase alone. Check the
same focused controls with Playwright 1.49 and 1.66 in separate environments.
The unique output directory retains all logs.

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
$out="$z/s429-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $base="9c4d4c97c3b37d002cccba5c1cf73e61186cc50c"
    git archive --format=zip --output="$out/base.zip" $base src
    if($LASTEXITCODE){throw 'baseline'}
    Expand-Archive -LiteralPath "$out/base.zip" -DestinationPath "$out/base"
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_outcome_snapshot.py tests/test_debug_cycle.py tests/test_state_budget.py tests/test_text_wait_budget.py tests/test_playwright_wait.py tests/test_expect_text.py tests/test_failure_diagnostics.py tests/test_nested_row_fingerprint.py tests/test_documentation.py tests/test_release_corpus.py --basetemp="$out/pytest" --tb=short *> "$out/pytest.log"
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
