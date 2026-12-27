# S8-438 · Native dropdown selection and timing comparisons

27 December 2026. Windows, Testence `codex/outcome-scopes` after
`ef6684c527e68b273b7f34735ef25db334ce511a`, NextDish synthetic checkout
`135437be8b459b826ef19cc776fbc177b5686580`. Python 3.13.11, Node 22.22.0,
Playwright Python 1.62.0. Driver coreBundle.js SHA-256
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.

## How an autosave could already have happened

[The old collision probe](../select/collision.md) requests value
`wanted`. The first label is `wanted` but its value is `other`.
The actual requested value is later. Re-read both synthetic receipts
in `outputs/s8155-20261221`. In `dispatch258.log` the DSL returned
success with the wrong value. In `dispatch259.log` it rejected the
result, but the wrong value was already selected and the change handler
had run once. No inference about a real server write.

Python converts a string, including a named value, to `valueOrLabel`.
Driver lines 16822, 54501 and the injected routine at 19475 show a
separate exact `value` field. The latter preserves whitespace and
excludes labels. Missing or disabled options stop before event dispatch.

[The adapter](../../../../src/testence/engine/playwright_wait.py) now
uses the exact filter for a native locator on that specific build,
including during tracing. One strict selectOption command retains the
full selector, frame timeout, visibility and enabled checks. No extra
DOM read, force or action retry. Version and capability checks precede
dispatch. The public fallback can still fire a mismatched change.
[The engine](../../../../src/testence/engine/playwright_cdp.py)
requires the complete reply to equal the single requested value on
both paths. Label selection stays public. Duplicate values require a
separate oracle. A successful command alone proves no persisted state.

## Saved evidence

Six paired CSS archives y, z, aa, ab, ac, ad in
[archive order](poll_context.py). Aligned 14,700 ended steps by sequence
with step-clock.json and checked selection boundaries by proof and step.
Each run had the same 164 value and 23 label positions. All selections
returned successfully. The archives contain no proof of a collision
or of elapsed time saved by this change.

| Historical sample | Count | Sum ms | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| Value step | 984 | 9991.8 | 9.95 | 13.8 |
| One nested other call per value step | 984 | 5930.811 | 5.861 | 8.73 |
| Label step | 138 | 1164.6 | 8.35 | 11.6 |

The nested host category is part of step time and includes overhead.
It does not isolate driver latency.

[Workload](../../../../src/testence/timing_workload.py) and
[step comparison](../../../../src/testence/timing_changes.py) both
require a consistent `by` at each selection's boundaries. A mode switch
changes the per-position operation digest even when totals match.
Missing, malformed or mixed modes block the percentage and exclude
the step match. No chosen text enters the digest via this field.
Regenerate older dropdown reports from their ledgers.

Kept the opening event reference while a step is active to avoid
allocating an extra tuple on every step. Compare four ABBA or BAAB
blocks per archive on already reconciled inputs with the parent.
All workload fields stayed equal except the NextDish operations digest.

| Inputs | Reads per version | Parent ms | Candidate ms | Faster blocks |
|---|---:|---:|---:|---:|
| Two 1,000-case archives, four workers | 16 | 2827.873 | 2846.876 | 5/8 |
| Six NextDish archives | 48 | 2721.427 | 2655.113 | 15/24 |

The sums moved +0.67% and −2.44% respectively on an uncontrolled host.
These measurements cover workload computation only. No speed claim.

Recomputed four paired reports with profile limit 5. The scale pair
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` matched
3,996 positions, 996 verified cases per side. Each NextDish pair matched
2,432 positions, 20 verified cases per side. No within-pair differences.
All four withheld the percentage for assurance_gap, nonpassing_test and
unsuccessful_run. NextDish also had unknown_network_mock_origin.
Last archive `s8295-chad-pairedcss` has outstanding failures in
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No product, PlanSpec, claim, assertion or CI changes.

## Checks performed

Ruff format and lint passed across 521 files, mypy across 157 source and
script files. AST enumeration only for [34 selection cases](../../../../tests/test_select_value.py)
and [18 timing cases](../../../../tests/test_timing_selection.py).
The additional review request received HTTP 429 and never queued.
No browser run or pytest execution on this revision. From the worktree root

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

$pw='.venv/Lib/site-packages/playwright'
$bundle="$pw/driver/package/lib/coreBundle.js"
Get-FileHash -Algorithm SHA256 $bundle | Select-Object -ExpandProperty Hash
Get-Content "$pw/_repo_version.py" | Select-Object -Last 4
Select-String -Path "$pw/_impl/_element_handle.py" -Pattern 'valueOrLabel=e|dict\(label=e\)'
Select-String -Path "$pw/_impl/_frame.py" -Pattern 'send\("selectOption"|def _timeout\('
Select-String -Path "$pw/_impl/_locator.py" -Pattern 'def select_option\(' -Context 0,15
Select-String -Path "$pw/_impl/_connection.py" -Pattern 'return result\[key\]|timeout_param = params.pop|timeout = timeout_calculator'
$src=Get-Content $bundle
$src[16821..16836]
$src[54500..54503]
$src | Select-String 'async _selectOption\(' -Context 0,23|Select-Object -First 1
$s=$src[19474]
$i=$s.IndexOf("valueOrLabel")
if($i -lt 450){throw 'driver changed'}
$s.Substring($i-450,1790)
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import ARCHIVES
from statistics import median
for n in (258,259):
    print(n,json.loads((z/f"dispatch{n}.log").read_text())["collision"])
counts=collections.Counter()
labels=collections.defaultdict(list)
inner=collections.defaultdict(list)
positions={}
for name in ARCHIVES:
    clock=json.loads((z/name.removesuffix("-pairedcss")/name/"step-clock.json").read_text())
    with (suite/"runs"/name/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450
    current={}
    for e,r in zip(ends,clock,strict=True):
        assert r[0]==e["seq"]
        op=e.get("operation") or {}
        if op.get("method")!="select": continue
        opening=starts[e["proof_id"],e["step"]]["operation"]
        by=op["by"]
        assert by in ("value","label") and by==opening["by"]
        assert opening["method"]=="select" and opening["dispatch"]=="not_called"
        assert e["status"]=="ok" and not e["children"] and op["dispatch"]=="returned"
        key=e["case_id"],e["variant_id"],e["step"]
        assert key not in current
        current[key]=by
        counts[by]+=1
        labels[by].append(e["duration_ms"])
        if by=="value":
            calls,ns,errors=r[-1]["other"]
            assert calls==1 and errors==0
            inner[by].append(ns/1e6)
    if positions: assert positions==current
    positions=current
print(collections.Counter(positions.values()),counts)
for key,rows in [*labels.items(),("value-other",inner["value"])]:
    print(key,len(rows),round(sum(rows),3),round(median(rows),3),round(sorted(rows)[int(.95*len(rows))],3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events
from testence import timing_workload as current
from time import perf_counter_ns
from types import ModuleType
import subprocess
base=ModuleType("testence.before")
base.__package__="testence"
exec(compile(subprocess.check_output(["git","show","ef6684c:src/testence/timing_workload.py"]),"before.py","exec"),base.__dict__)
from statistics import median
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    totals=[[],[]]
    ratios=[]
    for i,folder in enumerate(folders):
        raw=read_raw_run(folder)
        logical=reconcile_events(raw)
        expected=None
        for rep in range(4):
            order=[(i+rep)%2,1-(i+rep)%2]
            pair=[0,0]
            for j in (*order,*reversed(order)):
                proj=(base,current)[j]
                t=perf_counter_ns()
                report=proj.describe(raw,logical)
                elapsed=perf_counter_ns()-t
                totals[j].append(elapsed/1e6)
                pair[j]+=elapsed
                if expected is None: expected=report
                difference={k for k in expected if expected[k]!=report[k]}
                changed=set() if (j==i%2 or len(folders)==2) else {"operations"}
                if difference!=changed: raise ValueError((folder.name,difference))
            ratios.append(1-pair[1]/pair[0])
        print(folder.name,len(raw),report["verified"],report["confirmed"],report["bindings"][:12])
    print("ms before/after",[[len(ts),round(sum(ts),3),round(median(ts),3)] for ts in totals])
    print("pair median, faster, pairs, total %",round(100*median(ratios),2),sum(r>0 for r in ratios),len(ratios),round(100*(1-sum(totals[1])/sum(totals[0])),2))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
tree=ast.parse(Path("tests/test_select_value.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,math
tree=ast.parse(Path("tests/test_timing_selection.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
for pair in [[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],
             *[ [suite/"runs"/a,suite/"runs"/b] for a,b in zip(ARCHIVES[::2],ARCHIVES[1::2],strict=True)]]:
    doc=timing.compare_runs(*pair,profile_limit=5)
    work=doc["workload"]
    print(pair[0].name,pair[1].name,work["before"]["verified"],work["after"]["verified"],work["before"]["bindings"][:12],work["after"]["bindings"][:12],work["differences"],work["wall_change_pct"],doc["step_changes"].get("withheld"),doc["step_changes"]["matched"])
    print(work["before"]["issues"],work["after"]["issues"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/playwright_wait.py","tests/test_select_value.py","src/testence/timing_bindings.py","src/testence/timing_workload.py","src/testence/timing_changes.py","tests/test_timing_selection.py")
& .venv/Scripts/ruff.exe format --check --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
```

## Next proof on an authorized interactive host

Run sequentially on the pinned version. Require one correct input/change
pair in page and frame, no handler on a blocked field and no second
dispatch on errors. [The historical probe](../select/dispatch.py) uses
the same current engine for both envelopes, so its envelope timings
cannot measure the driver change. Save receipts under the fresh lab path.
Follow with the [click wait study](click-seek.md) before changing any
interaction waits.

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
$id=[guid]::NewGuid().ToString("N")
$lab="$z/s438-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_select_value.py tests/test_ui_select.py tests/test_private_fingerprints.py tests/test_playwright_wait.py tests/test_timing_selection.py tests/test_timing_changes.py tests/test_timing_workload.py tests/test_workload_projection.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'selection or comparison'}
    & $tv -B docs/audits/2026-12-23/select/dispatch.py > "$lab/dispatch.json"
    if($LASTEXITCODE){throw 'driver'}
    $receipt=(Get-Content "$lab/dispatch.json" -Raw|ConvertFrom-Json).collision
    if($receipt.raw_selected_wrong_value -ne $true -or $receipt.dsl -ne 'returned' -or $receipt.dsl_selected_wrong_value -ne $false -or $receipt.changes -ne 1){throw 'collision'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
