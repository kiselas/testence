# S8-464 · From the menu action to the enabled button

Parent `8d53a7549c4b2fd9e7aa4dddf10e928c1c15d7a2` on
`codex/outcome-scopes`, 27 December 2026. Windows 11, Python 3.13.11,
Playwright 1.62.0, single Chromium Headless Shell worker. Archived synthetic
NextDish revision `135437be8b459b826ef19cc776fbc177b5686580`.
Lab only. No application, UI plan, CI, shipping driver or release changes.

## Archived comparison

The [adjacent step comparison](step-offsets.md) found opposing changes
in 40 of 72 transitions. The [new report](transition_report.py) checked
all 144 archived menu clicks and their immediate enabled results against
the case, step numbers, expected button, successful leaves, fingerprint,
run, owner and revisions. See [click observations](click-intervals.md)
for the one-input check. The table sums the two recorded durations per
transition, excluding the gap. P95 uses nearest rank.

| Positions | Count | Click p50 ms | Enabled p50 ms | Pair p50 ms | Pair p95 ms | Pair sum ms |
|---|---:|---:|---:|---:|---:|---:|
| First | 6 | 661.25 | 90.55 | 770.95 | 973.9 | 4,503.4 |
| Later | 138 | 271.5 | 63.2 | 334.55 | 389.2 | 47,052.0 |
| All | 144 | 272.35 | 63.4 | 337.0 | 442.9 | 51,555.4 |

Every first transition was CORE-460 s10 → s11, «Создать банкет».
The other 23 in each run checked «Новый шаблон», s8 → s9 except
CORE-455 s10 → s11. Order, test and button are confounded. Never
attribute this difference to cold startup alone. Later cases account
for 91.3% of the combined time. Prioritize a reduction in their total
and p95 while retaining first-case protection. There is no DOM clock,
continuous host span or speedup measurement in those archives.

## New paired measurement

[The plugin](bundle_plugin.py) accepts `S8464_TRANSITION=1` only with
the serial dashboard experiment and excludes the heading schedule trial.
[The host clock](dashboard_clock.py) takes monotonic stamps at entry to
the click start and enabled end emitters. This includes the inter-step
gap. The sole menu read moves after the enabled result is recorded,
outside this interval. In this mode the dashboard row keeps the click
end key and its original DOM click point. Its read timestamp is later.
Old modes retain their existing read point.

[The DOM observer](dashboard_watch.js) runs only on the private main
document. After the trusted click it watches for the case-specific button
on /banquets, rejecting stale results, ambiguous matches, removal of
the sampled node, and a missing or unusable final button. It samples
geometry and style, which can affect layout. It cannot certify continuous
visibility, lack of occlusion, or backend correctness. The original
Playwright action, enabled check, oracles and failures remain mandatory.
No clock receipt earns UI or assurance credit.

Use the same document for link → input → button. The signed interval
from the button marker to the host end stamp uses read minus ready,
less the host tail before evaluation. Allow the full read round trip
and 1 ms uncertainty per DOM timestamp, assuming equal clock rates.
Negative upper bounds mean the marker came later. Zero crossings leave
the order uncertain. Preserve those results. No common origin is assumed.
The report requires 24 complete pairs and both clock files.
Use alongside the [dashboard checks](dashboard-clock.md) and
[seek analysis](click-seek.md).

## Verification

Read only `$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss/run.jsonl`.
Last run `s8295-chad-pairedcss`. Existing failures CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142. No new run ID.
Ruff caught shadowing of the owner thread. Mypy identified ambiguous
event and stack types and missing guards for page and case. Fixed and
checked five Python files, 549 Ruff project files, 159 mypy source
files and Node syntax. The [40 report checks](test_transition_report.py)
and [18 browser controls](transition_lab.py) were counted statically.
No pytest, browser, synthetic fault or live field execution on the
primary laptop under its background rules.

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
$files=@("$p/dashboard_clock.py","$p/bundle_plugin.py","$p/transition_lab.py","$p/transition_report.py","$p/test_transition_report.py")
node --check "$p/dashboard_watch.js"
if($LASTEXITCODE){throw 'observer syntax'}
node --check "$p/click_watch.mjs"
if($LASTEXITCODE){throw 'driver syntax'}
& .venv/Scripts/ruff.exe format --check --no-cache @files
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
$env:MYPYPATH="$suite;$fw/src"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["docs/audits/2026-12-23/playwright-diagnostics/dashboard_clock.py","docs/audits/2026-12-23/playwright-diagnostics/bundle_plugin.py","docs/audits/2026-12-23/playwright-diagnostics/transition_lab.py","docs/audits/2026-12-23/playwright-diagnostics/transition_report.py","docs/audits/2026-12-23/playwright-diagnostics/test_transition_report.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
lab=ast.parse((p/"transition_lab.py").read_text(encoding="utf-8"))
print("browser controls",len(next(s.value.elts for s in lab.body if isinstance(s,ast.Assign) and s.targets[0].id=="MODES")))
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
from testence.evidence import read_serial_ledger
from transition_report import steps,targets
from math import ceil
from statistics import median
all_rows=[]
def stats(rows):
    for values in zip(*rows,strict=True):
        print(tuple(round(x,2) for x in (sum(values),median(values),sorted(values)[ceil(len(values)*.95)-1])),end=" ")
    print()
for tag in ARCHIVES:
    events=list(read_serial_ledger(suite/"runs"/tag))
    index=steps(events,targets(events,tag))
    assert len(index)==24
    rows=[(a,b,round(a+b,1)) for case,a,b in index.values()]
    print(tag,next(iter(index.values()))[0],rows[0])
    all_rows.append(rows)
stats([r[0] for r in all_rows])
stats([item for r in all_rows for item in r[1:]])
stats([item for r in all_rows for item in r])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an authorized host

Use a fresh PowerShell and the pinned isolated NextDish stand. Keep all
eight arms sequential. g/h omit both observers, a/f add the transition
observer, b/e also trace native seek, c/d use the denser seek experiment.
Compare observer cost and module duration in both orders. Require lower
later host total and p95 in both comparisons before further consideration.
Inspect first cases separately. Reject extra inputs, missed defects,
timing transferred to the enabled check without combined gain, or
first-case regressions. Retain the [earlier field gates](click-seek.md)
including 1,063 observations, 408 oracles, 1,783 operations and the same
four first violations. Inspect driver CPU, poll counts and DOM lag.
Keep logs under `$lab` and transition-clock.json, dashboard-clock.json,
click-host.json, click-driver.json, step-clock.json and seek.json where
enabled under `$out/$run`. No default change on these results alone.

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
$id=[guid]::NewGuid().ToString("N").Substring(0,8)
$lab="$z/s464-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/seek_lab.py" "$lab/synthetic" *> "$lab/synthetic.log"
    if($LASTEXITCODE){throw 'synthetic clicks'}
    & $tv -B -u "$p/dashboard_lab.py" "$lab/dashboard" *> "$lab/dashboard.log"
    if($LASTEXITCODE){throw 'menu observer'}
    & $tv -B -u "$p/transition_lab.py" "$lab/transition" *> "$lab/transition.log"
    if($LASTEXITCODE){throw 'button observer'}
    $env:S8348_EARLY='1'
    $env:S8344_PORT='normal'
    $env:S8345_READER='session'
    $env:S8339_DETAIL='1'
    $env:S8335_CLOCK='1'
    $env:S8307_CHANNEL='1'
    $env:S8301_CHANNELS='1'
    $env:S8310_CLICK='1'
    $env:S8315_FINGERPRINT='1'
    $env:S8316_SCAN='1'
    $env:S8305_ARM='shell-port'
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    foreach($side in 'g','a','b','c','d','e','f','h'){
        $watch=$side -notin 'g','h'
        $env:S8371_DASHBOARD=if($watch){'1'}else{$null}
        $env:S8464_TRANSITION=$env:S8371_DASHBOARD
        $tag="button$id$side"
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $env:S8435_SEEK=switch($side){
            'g' {$null}
            'h' {$null}
            'a' {$null}
            'f' {$null}
            'b' {'native'}
            'e' {'native'}
            default {'denser'}
        }
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$lab/field-$side.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$lab/compare-$side.log"
        if($LASTEXITCODE){throw "module $tag"}
        if(!$watch){
            foreach($file in 'transition-clock.json','dashboard-clock.json','seek.json'){
                if(Test-Path "$out/$run/$file"){throw "unexpected $file"}
            }
            continue
        }
        & $tv -B -u "$p/transition_report.py" $suite "$out/$run" *> "$lab/transition-$side.log"
        if($LASTEXITCODE){throw "transition $tag"}
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" *> "$lab/dashboard-$side.log"
        if($LASTEXITCODE){throw "dashboard $tag"}
        if($env:S8435_SEEK){
            & $tv -B -u "$p/seek_report.py" $suite "$out/$run" $env:S8435_SEEK *> "$lab/seek-$side.log"
            if($LASTEXITCODE){throw "seek $tag"}
        } elseif(Test-Path "$out/$run/seek.json"){throw "unexpected traces $tag"}
    }
} finally {
    $env:S8435_SEEK=$null
    $env:S8464_TRANSITION=$null
    $env:S8371_DASHBOARD=$null
    $lock.Dispose()
}
```
