# S8-524 · How much of a hidden wait follows a save?

28 December 2026. Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` at parent
`bc02d2d39c3e938ec999abab6163efe69c1b2381` with this lab change.
Synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No runtime, installed driver, application, plan, CI/CD or release changes.

## Archived measurements

The [six saved modules](step-sources.md) have 264 successful hidden
steps following a Save click. The first three saves in each of eight cases
cover food, drink and cake. There are also six hidden checks per module
outside these save paths. They are a comparison group with different work.

| Steps across y, z, aa, ab, ac, ad | n | Total wait_for ms | Median ms | p95 ms | Other own time ms | Additional calls |
|---|---:|---:|---:|---:|---:|---:|
| Food, drink and cake | 144 | 11,100.826 | 75.317 | 97.696 | 463.932 | 1 |
| Subsequent edits | 120 | 9,467.946 | 80.803 | 97.885 | 382.317 | 3 |
| Other hidden steps | 36 | 74.469 | 1.912 | 3.604 | 85.305 | 0 |

All 264 saves exceeded 50 ms inside the native waits. Those calls took
20,568.773 of 21,415.022 ms of exclusive hidden-step time (96.05%).
The other 846.249 ms includes work such as fingerprint collection.
The native total includes application latency. The archive has no page
mutation marks or internal polls. It cannot establish the removable share
or a gain on a 1,000-case run. Keep the existing wait schedule.

## Join each call once

The [page observer](save-clock.md) bounds the time of its first callback
for a closing dialog relative to the final host reply. S8524_POLLS=1
also enables the [Python observer](hidden_probe.py) and the hidden branch
of the [driver observer](poll_watch.mjs). Both are confined to this lab.
The driver file hash is pinned to
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
See coreBundle.js lines 23187–23224 and 23446–23480. At 100 ms,
the recurring timer is 20 ms. A completed gap includes scheduling.

The [reader](hidden_polls.py) binds hidden-host.json and hidden-driver.json
by session, step-clock.json digest on the host side, step end, call
ordinal, increasing connection ID, budget and status. Reconcile all 50
positions against native-waits.json and the per-case test.waits totals.
Allow one half microsecond of rounding per repeated wait. Reject unused
records, wrong order, extra calls, late entries, callback or lookup errors,
overlaps, non-strict dispatch and receipts from the wrong arm. A cut
lookup ends at cancellation. A timeout between polls stays in the tail.
No new page command is sent. The observations retain no locator, node,
text, failure payload or response body. The text observer remains separate.

For a host call starting at t with duration H, the driver duration D fits
inside it. Let R be the last host reply in that step. The closure callback
in driver-relative time lies between R − lag_max − (t + H − D)
and R − lag_min − t. Use the full outside-driver time as uncertainty.
The model assumes comparable monotonic clock rates within one wait and
retains the page clock guard. Intersect each interval with time after the
latest possible closure for the lower bound and after the earliest for
the upper. Signed lag survives until that intersection. A closure callback
can trail an actual DOM change. A positive overlap does not guarantee
that another poll would already have succeeded.

The [report](save_report.py) partitions native span into setup, lookup,
other_callback, gap, tail, outside_driver and between_calls. Lookup includes
the browser round trip for callOnSelectorHandle. Other callback time includes
prechecks and reading the result handle. The remainder outside the driver
also includes host scheduling. Node CPU is process-wide during each call.
CPU, gap_without_timer and both after-closure bounds overlap wall components.
Never add them to the partition. All reported durations are ms.

## Decision and proof status

The serial series uses plain, page, page plus driver, page plus driver,
page, plain. Compare b−a and e−f for page overhead, c−b and d−e for
driver overhead. Keep all six non-save controls in other_hidden per run.
Preserve the four-run save523 report. Require the same transcript,
1,833 typed operations, 148 context edges, 44 visible results and 17
later independent checkpoints per module. Keep 1,063 observed assertions,
408 oracle events, traffic and outcome equivalence per [S8-523](save-clock.md).
Last stored run `s8295-chad-pairedcss` has 20 verified cases and four violations
at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

Prioritize a separate interval experiment only if the median lower bound
of timed_gap_after_min is positive on both instrumented arms and exceeds
the absolute paired median native shift from adding the driver in both
directions. Otherwise inspect the lookup bounds, page latency and observer
noise first. Check CPU, calls, full path p95 and the same defect detections
before considering any runtime change. No threshold on percentage gain.

Ruff checked seven lab files and 605 project files. Mypy passed on
163 project files, seven lab files and four files with function body
checking. Node syntax and diff checks passed. The [60 new controls](test_hidden_polls.py)
are counted statically. They include clock bounds, IDs, retries, cuts,
arm ordering and a local Chromium case. Pytest and the fresh series
are pending under the device policy. No new run ID or measured speedup.

## Reproduce the archive and static checks

Run from the Testence worktree in PowerShell. Use existing sanitized
step-clock.json and ledgers in the pinned pairedcss archives.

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
$driver='.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js'
Get-FileHash $driver|Select-Object -ExpandProperty Hash
Get-Content $driver |Select-Object -Skip 23186 -First 38
Get-Content $driver |Select-Object -Skip 23444 -First 34
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from collections import Counter,defaultdict
from statistics import median
from math import ceil
from save_report import paths
from step_sources import CAPTURES, read_capture
from step_clock_check import validate
from hidden_contract import HIDDEN
from hidden_contract import SAVES,PREFIX
base={(PREFIX+str(k),f"s{i}") for k,ids in SAVES.items() for i in ids[:3]}
dist=defaultdict(list)
for tag in CAPTURES:
    name,events,clocks,*_=read_capture(suite,z,tag)
    indices={end-3 for end in paths(events)}
    per=Counter()
    for e,own,cmd,rest,_ in validate(events,clocks):
        key=e["case_id"],e["step"]
        if key not in HIDDEN:continue
        n=e["seq"]
        calls,ns,raised=cmd["wait_for"]
        assert calls==raised+1 and e["status"]=="ok"
        group=("menu" if key in base else "edits") if n in indices else "other"
        per[group]+=1
        per["retry "+group]+=raised
        dist[group].append(ns/1e6)
        dist[group+" rest"].append((own-ns)/1e6)
        if n in indices:
            dist["saved"].append(ns/1e6)
            dist["saved rest"].append((own-ns)/1e6)
            dist["saved own"].append(own/1e6)
    assert [per[x] for x in ("menu","edits","other")]==[24,20,6]
    print(tag,per)
for k,v in dist.items():
    print(k,len(v),round(sum(v),3),round(median(v),3),round(sorted(v)[ceil(.95*len(v))-1],3),
          [sum(x<=b for x in (v)) for b in (25,50,75,90,100)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_hidden_polls.py").read_text(encoding="utf-8"))
sets={s.targets[0].id:s.value.elts for s in node.body if isinstance(s,ast.Assign) and isinstance(s.value,(ast.List,ast.Tuple))}
print(sum(math.prod(len(sets[d.args[1].id] if isinstance(d.args[1],ast.Name) else d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/hidden_probe.py","$p/hidden_polls.py","$p/test_hidden_polls.py","$p/poll_probe.py","$p/save_report.py","$p/bundle_plugin.py","$p/step_clock.py")
node --check "$p/poll_watch.mjs"
if($LASTEXITCODE){throw 'js'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'lab lint'}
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
$env:MYPYPATH="$fw/src;$fw/$p;$suite"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --explicit-package-bases @files
if($LASTEXITCODE){throw 'mypy changed'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs --explicit-package-bases "$p/hidden_probe.py" "$p/hidden_polls.py" "$p/save_report.py" "$p/test_hidden_polls.py"
if($LASTEXITCODE){throw 'mypy changed'}
```

## Next serial proof on an authorized interactive host

Use a fresh shell with the isolated stand available. The lab logs go in
outputs/s8155-20261221/s524-<id> with paths.json. Each run's clocks
are under s8295-chsave524<id><side> beside the existing diagnostics,
in the subdirectory named for the pairedcss run. A module exit of one
requires verification of all four known violations. Stop on any drift.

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
$lab="$z/s524-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_hidden_polls.py" "$p/test_save_clock.py" "$p/test_path_clock.py" "$p/test_native_waits.py" "$p/test_event_clock.py" "$p/test_seek_pairs.py" "$p/test_transition_report.py" "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/step_clock_lab.py" "$lab/nested" *> "$lab/nested.log"
    if($LASTEXITCODE){throw 'nested clocks'}
    & $tv -B -m pytest -q tests/test_hidden_probes.py tests/test_timing_contexts.py tests/test_state_deadline.py tests/test_visibility_probes.py tests/test_text_probes.py tests/test_secondary_waits.py --testence-headless --basetemp="$lab/runtime" --tb=short *> "$lab/runtime.log"
    if($LASTEXITCODE){throw 'runtime controls'}
    if((git -C $nd rev-parse HEAD) -ne '135437be8b459b826ef19cc776fbc177b5686580'){throw 'NextDish revision'}
    foreach($key in 'S8435_SEEK','S8464_TRANSITION','S8371_DASHBOARD','S8375_POLL','S8422_CATALOG','S8386_VISIBILITY','S8523_SAVE','S8524_POLLS'){
        if(Test-Path "Env:$key"){throw 'use a fresh shell'}
    }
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
    $series="save524$id"
    $tags=@()
    foreach($side in 'a','b','c','d','e','f'){
        $tag="$series$side"
        $tags+="shell:$tag"
        $env:S8523_SAVE=if($side -in 'b','c','d','e'){'1'}else{$null}
        $env:S8524_POLLS=if($side -in 'c','d'){'1'}else{$null}
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        Get-CimInstance Win32_Processor | Select-Object LoadPercentage > "$lab/load-before-$side.txt"
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$lab/field-$side.log"
        $rc=$LASTEXITCODE
        Get-CimInstance Win32_Processor | Select-Object LoadPercentage > "$lab/load-after-$side.txt"
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        if(!(Test-Path "$out/$run/step-offsets.json")){throw "missing offsets $tag"}
        & $tv -B -u "$p/channel_module.py" $suite $z --typed-hidden "shell:$tag" *> "$lab/compare-$side.log"
        if($LASTEXITCODE){throw "module $tag"}
    }
    & $tv -B -u "$p/channel_module.py" $suite $z --typed-hidden @tags *> "$lab/modules.log"
    if($LASTEXITCODE){throw 'module comparison'}
    & $tv -B -u "$p/save_report.py" $suite $z $series > "$lab/paths.json" 2> "$lab/paths.log"
    if($LASTEXITCODE){throw 'save paths'}
} finally {
    $env:S8524_POLLS=$null
    $env:S8523_SAVE=$null
    $lock.Dispose()
}
```
