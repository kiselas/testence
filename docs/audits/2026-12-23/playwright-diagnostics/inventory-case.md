# S8-444 · A focused screen reference for one case and variant

27 December 2026 on Windows 11 with Python 3.13.11. Testence
`codex/outcome-scopes` after `f5640c6`. Synthetic NextDish checkout
`135437be8b459b826ef19cc776fbc177b5686580`. Read existing archives from
`$suite/runs`. No new run, application, CI, browser or assurance changes.

## Authoring workflow

The [inventory command](../../../../src/testence/cli.py) now accepts
`--case-id` and an optional `--variant-id`. The [reader](../../../../src/testence/inventory.py)
loads the entire reconciled run. Resolve one project and variant from
test starts. Include all their attempts. Require matching project, case,
variant, test, worker, attempt and proof on screen events. Reject a known
proof reused under a different case or variant and refuse an ambiguous
selection. Hints remain advisory. No new URL collection.

Keep focused output separate under cases/ and verify stored page ownership
and scope before merging. Existing full inventory documents retain their
paths. Scoped documents retain normal multi-run merging within their scope.
See the [English](../../../en/authoring-generators.md) and
[Russian](../../../ru/authoring-generators.md) examples.

## Results

[The 164-test archives](inventory-cost.md) nd058-463, nd058-470 and
nd058-476 all have one shared attempt ID. Compared projected screen facts
against a second selection using only the independently recorded proof ID
of the start. All six dictionaries matched.

| Case | Variant | Selected inventory events | Targets | API entries | Traps | Text samples |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| table-service.ru.core-341 | default | 167 | 22 | 12 | 2 | 6 |
| public-menu.ru.core-139 | variant-d8111a54f0ee2a053071 | 77 | 29 | 5 | 0 | 4 |

For each archive the full CORE-341 proof still has 35 assertions and five
clock calls. The [reload failure](clock-scope.md) remains. CORE-139 has
six assertions. The filtered inventory consumes only starts, terminals,
steps and network facts. It is not a filtered assertion report.

Measured after load, four serial blocks per mode in ABBA BAAB order.
Median milliseconds for all cases / one CORE-341 selection including
identity checks were 118.006 / 29.127, 116.085 / 30.086 and
103.417 / 27.770 respectively. These workloads differ. No end-to-end
CLI or test acceleration is inferred.

Last archive nd058-476. Actual CLI output under the ignored
`$z/inventory444-48a2cbb5f7af4f4382543909297ae8d5`. Counted visible
Markdown characters before the embedded merge comment. File sizes
include this comment.

| Output | Files | Visible characters | Bytes |
| --- | ---: | ---: | ---: |
| Whole archive | 19 | 208545 | 884035 |
| cases/fa72dcffa85236a6e19d (CORE-341) | 2 | 4774 | 15713 |
| cases/affbaf41f856582e7871 (CORE-139) | 1 | 4601 | 16703 |

Both selections produced unchanged files after generating the full
inventory to the same parent and repeating the two CLI commands. CORE-341
has one failure-pack page and an unknown page with all 22 targets.
The custom intents still do not identify their routes.

## Checks and commands

Ruff checked lint and formatting on 528 files. Mypy passed on src/scripts
(157 files) and the three edited files. Python 3.10 syntax and diff checks
passed. [18 new controls](../../../../tests/test_inventory_case.py) await
pytest. The initial invocation with `python -m testence` failed because
there is no package `__main__`. Used `python -m testence.cli` successfully.
From the worktree root with a fresh destination below.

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
$files=@("src/testence/inventory.py","src/testence/cli.py","tests/test_inventory_case.py")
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/inventory.py","src/testence/cli.py","tests/test_inventory_case.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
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
from testence.metrics import load_run
from testence import inventory
from time import perf_counter_ns
from statistics import median
cases=["table-service.ru.core-341","public-menu.ru.core-139"]
for n in [463,470,476]:
    root=suite/"runs"/f"nd058-{n}"
    events=load_run(root)
    def project(case):
        if case is None:
            rows=events
        else:
            scope,rows=inventory._case_events(events,case,None)
        return inventory.collect(rows,root)
    for case in [None,*cases]:
        pages=project(case)
        print(n,case,len(pages),[sum(len(p[k]) for p in pages.values()) for k in ("targets","api","traps","expect_text_samples")])
        if case:
            scope,rows=inventory._case_events(events,case,None)
            owner=next(e for e in events if e["kind"]=="test.start" and e["case_id"]==case)
            relevant=[e for e in events if e.get("proof_id")==owner["proof_id"]]
            assert pages==inventory.collect(relevant,root)
            assert all(e.get("proof_id")==owner["proof_id"] for e in rows)
            print(scope["variant_id"],len(rows),sum(e["kind"]=="assertion" for e in relevant),sum((e.get("operation") or {}).get("method","").startswith("clock_") and e["kind"]=="step.start" for e in relevant))
    times=[[],[]]
    for j in [0,1,1,0,1,0,0,1]:
        t=perf_counter_ns()
        pages=project(cases[0] if j else None)
        times[j].append(round((perf_counter_ns()-t)/1e6,3))
        del pages
    print(times,[round(median(t),3) for t in times],flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$id=[guid]::NewGuid().ToString("N")
$dest="$z/inventory444-$id"
$env:PYTHONPATH="$fw/src"
foreach($params in @(@('--case-id','table-service.ru.core-341'),@('--case-id','public-menu.ru.core-139','--variant-id','variant-d8111a54f0ee2a053071'))){
    $log=& $tv -B -m testence.cli inventory "$suite/runs/nd058-476" --out "$dest" --json @params
    if($LASTEXITCODE){throw "inventory"}
    $report=$log | ConvertFrom-Json
    $report.out; $report.pages | Select-Object targets,api_calls,traps,expect_text_samples,status | ConvertTo-Json
    $report.pages | ForEach-Object {
        $file = Get-Item -LiteralPath $_.path
        $text = Get-Content -Raw -Encoding UTF8 -LiteralPath $_.path
        [pscustomobject]@{Bytes=$file.Length; VisibleChars=$text.IndexOf('<!-- testence:inventory ')}
    }
}
$dest="$z/inventory444-$id"
$env:PYTHONPATH="$fw/src"
$full=& $tv -B -m testence.cli inventory "$suite/runs/nd058-476" --out "$dest" --json
if($LASTEXITCODE){throw 'report'}
$all=$full | ConvertFrom-Json
$stats = foreach($page in $all.pages) {
    $text=Get-Content -Encoding UTF8 -Raw -LiteralPath $page.path
    [pscustomobject]@{Chars=$text.IndexOf('<!-- testence:inventory '); Bytes=(Get-Item -LiteralPath $page.path).Length}
}
$stats | Measure-Object -Property Bytes,Chars -Sum | Select-Object Count,Sum,Property
foreach($params in @(@('--case-id','table-service.ru.core-341'),@('--case-id','public-menu.ru.core-139','--variant-id','variant-d8111a54f0ee2a053071'))){
    $log=& $tv -B -m testence.cli inventory "$suite/runs/nd058-476" --out "$dest" --json @params
    if($LASTEXITCODE){throw "inventory"}
    $report=$log | ConvertFrom-Json
    $report.out; $report.pages | Select-Object targets,api_calls,traps,expect_text_samples,status | ConvertTo-Json
    $report.pages | ForEach-Object {
        $file = Get-Item -LiteralPath $_.path
        $text = Get-Content -Raw -Encoding UTF8 -LiteralPath $_.path
        [pscustomobject]@{Bytes=$file.Length; VisibleChars=$text.IndexOf('<!-- testence:inventory ')}
    }
}
```

Pending serial checks on an authorized host.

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
$lab="$z/s444-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_inventory_case.py tests/test_inventory_scope.py tests/test_inventory.py tests/test_step_operation.py tests/test_assurance_projection.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'inventory projection'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
