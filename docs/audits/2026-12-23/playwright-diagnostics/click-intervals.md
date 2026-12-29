# S8-462 · Separate link discovery from pointer retries

Parent `0ba2eec356387cba8d34ac825f916b7c6ed4830b` on
`codex/outcome-scopes`, 27 December 2026. Windows 11, Python 3.13.11,
Playwright 1.62.0, synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Analysis of existing
recordings only. No driver, shipping engine, application, CI or plan change.

## Decision

Keep the first search as the priority for the menu. In the six serial
[paired CSS runs](click-seek.md) there were exactly 144 first menu
entries, 36,038.131 ms from driver entry to the first pointer attempt,
one input per click and **zero** pointer retries. The other 3,564 DSL
clicks spent 18,579.881 ms before the first attempt. Only six of those
clicks retried, once each, all after a covering element. Total time
from retry to check was 0.102 ms, excluding the check itself. Each run
also has 43 other Frame.click calls outside this DSL sample.

These runs lack the DOM marker and per-poll timestamps. No part of
36 seconds is attributed to avoidable delay on NextDish. Use the
[existing observer](dashboard_watch.js) and the [instrumented outer
loop](seek_watch.mjs) together in the next paired trial. No reason to
change pointer retry frequency on this evidence.

## What the two delays look like

Reused [S8-310](click-cost.md) under `$z/click310-a`. Joined all 280
recorded calls, host IDs and DSL steps on the observed side across
eight folders. Rechecked the visible result for claim banquets,
assertion state and the expected adverse outcomes. The original fixture
checked trusted input during capture. The saved row contains a duration,
not a new independent measurement of event trust.

Times in milliseconds. One delayed mount and one delayed enablement
per channel in pair zero, so these illustrate attribution, not frequency.
The marker is insertion for case 340-39-0 and becoming enabled for
case enable-40-0. Seek ends at the first pointer attempt.

| Channel and call ID | Marker to trusted click | Seek | Seek after marker | Retries | Retry to check after marker |
|---|---:|---:|---:|---:|---:|
| Chromium 251, mount | 515.9 | 835.818 | 478.570–495.362 | 0 | 0 |
| Headless Shell 251, mount | 522.7 | 842.620 | 498.516–505.044 | 0 | 0 |
| Chromium 257, enabled | 23.2 | 19.859 | 0 | 4 | 0–3.359 |
| Headless Shell 257, enabled | 509.8 | 15.800 | 0 | 5 | 489.955–497.429 |

For 128 immediate mounts per channel after warmup, median seek was
19.603 and 15.044 ms. A marker preceding the call can cover the entire
seek. That duration still includes mandatory checks and selector work.
The archive lacks individual lookup callbacks so the gap breakdown
cannot be reconstructed from these older rows.

## What the report counts

The installed coreBundle.js SHA-256 is
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
Outer lookup delays (23446) and pointer delays (19778) are distinct.
The second loop can wait 500 ms after repeated failed actionability checks.

[The report](seek_report.py) bounds the marker using driver input and
done, the DOM-to-click duration and 1 ms uncertainty per DOM timestamp.
Assume equal clock rates and delivery inside the input interval.
Convert the duration to nanoseconds with outward rounding before
subtracting it from integer driver timestamps. Do not equate time origins.
A DOM marker does not establish actionability or selector uniqueness.

* after_marker_min/max bound the part of seek after the marker.
* gap_after_min/max cover only disjoint gaps between outer callbacks
  after the marker. They are included in the first interval. Preserve
  next_floor for a marker strictly inside a single gap.
* retry_after_min/max measure only disjoint retry-to-check intervals
  after the marker in the pointer phase. This can include prechecks and
  scheduler delay. The [fixture](seek_lab.py) additionally reports this
  pair against the enablement marker, outside the mount aggregate.

The [controls](test_seek_report.py) now include 21 more cases for partial
overlap, multiple gaps, retry boundaries, timestamp types, lost stages and
large origins. Python 3.10 parsing counted 74 in total. Ruff passed for
548 project and three lab files, mypy for 159 and three. Node parsed both
observers. No new pytest, browser run, failure trace or speedup claim.
Last saved field run s8295-chad-pairedcss retains the four known violations
at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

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

$files=@("$p/seek_report.py","$p/seek_lab.py","$p/test_seek_report.py")
node --check "$p/seek_watch.mjs"
if($LASTEXITCODE){throw 'seek syntax'}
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
for f in ["seek_lab.py","seek_report.py","test_seek_report.py"]:
    source=ast.parse((p/f).read_text(encoding="utf-8"),feature_version=(3,10))
def size(param):
    v=param.args[1]
    if isinstance(v,ast.Call) and v.func.id=="range": return len(range(*map(ast.literal_eval,v.args)))
    return len(v.elts)
counts=[math.prod(size(d) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$f=".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js"
(Get-FileHash $f).Hash
$src=Get-Content $f
$src[19776..19836]
$src[23444..23472]
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from statistics import median
import click_compare as cc
from late_link import validate
from seek_report import marker
for channel in ("chromium","chromium-headless-shell"):
    times=[]
    for pair in range(4):
        folder=z/"click310-a"/f"{channel}-{pair}-1"
        path=folder/"steps/run.jsonl"
        events=[json.loads(line) for line in path.read_bytes().splitlines()]
        data=json.loads((folder/"samples.json").read_bytes())
        validate(path,data)
        calls,steps=cc.receipts(folder,events)
        driver=json.loads((folder/"click-driver.json").read_bytes())
        expected=[0]*33 + (["absent","duplicate","covered","disabled","hidden","broken",340,"enable"] if not pair else [])
        assert [r["mode"] for r in data]==expected
        for i,(row,wire,step,(cost,marks)) in enumerate(zip(data,driver,steps,calls,strict=True)):
            assert row["index"]==i and row["preflight"] is False
            mode=row["mode"]
            assert row["case"]==step["test"]==f"{mode}-{i}-0"
            if mode not in (0,340,"enable"):
                continue
            assert row["budgets"]==[4000] and row["observed"]==[]
            assert marks["input"]==marks["done"]==1 and marks["attempt"]==1
            if mode!="enable":
                assert marks["retry"]==0
            lag=row["after_enable_ms"] if mode=="enable" else row["lag_ms"]
            sample=marker(wire,lag)
            assert cost["seek"]==sample.attempt-sample.begin
            interval=[v/1e6 for v in sample.overlap(sample.begin,sample.attempt)]
            if mode:
                print(channel,mode,wire["id"],"lag",round(lag,3),"seek",cost["seek"]/1e6,
                      "marker relative to begin",[(x-sample.begin)/1e6 for x in (sample.earliest,sample.latest)],
                      "overlap",interval,"retries",marks["retry"],"retry overlap",[v/1e6 for v in sample.retry_overlap()])
            elif i:
                times.append((cost["seek"]/1e6,*interval))
    print(channel,len(times),"total", [round(sum(v),3) for v in zip(*times)],"median",[round(median(v),3) for v in zip(*times)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import ARCHIVES
sys.path.insert(0,str(Path("src").resolve()))
from click_compare import receipts
from testence.evidence import read_serial_ledger
from dashboard_report import targets
totals=collections.defaultdict(list)
for tag in ARCHIVES:
    folder=z/tag.split("-pairedcss")[0]/tag
    ledger=list(read_serial_ledger(suite/"runs"/tag))
    pairs,steps=receipts(folder,ledger)
    menu={key for key,(_,kind) in targets(ledger,tag).items() if kind==2}
    assert len(menu)==24 and len(pairs)==618
    wire={r["id"]:r["events"] for r in json.loads((folder/"click-driver.json").read_bytes())}
    host=json.loads((folder/"click-host.json").read_bytes())
    for step,call,(cost,marks) in zip(steps,host,pairs,strict=True):
        events=wire[call["ids"][0]]
        key="menu" if step["seq"] in menu else "other"
        assert marks["input"]==marks["done"]==marks["attempt"]==1
        totals[key].append((cost["seek"]/1e6,cost["retry"]/1e6,marks["retry"]))
        for i,(name,at) in enumerate(events):
            if name=="retry":
                assert events[i+1][0]=="check"
                totals["reason-"+events[i-1][0]].append((0,(events[i+1][1]-at)/1e6,1))
for k,values in totals.items():
    print(k,len(values),[round(sum(v),3) for v in zip(*values)],"retried",sum(bool(v[-1]) for v in values),"max retry sum",max(v[1] for v in values))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available host

Use the [original admission criteria](click-seek.md) and keep the logged
UI and oracle failures. Compare the lower and upper gap estimates, CPU,
poll count and total time through the following enabled button. Reject
duplicate input, missed errors or a faster click that merely shifts work.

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
$lab="$z/s462-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q "$p/test_seek_report.py" "$p/test_poll_spans.py" --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'report controls'}
    & $tv -B -u "$p/seek_lab.py" "$lab/synthetic" *> "$lab/synthetic.log"
    if($LASTEXITCODE){throw 'synthetic clicks'}
    & $tv -B -u "$p/dashboard_lab.py" "$lab/dashboard" *> "$lab/dashboard.log"
    if($LASTEXITCODE){throw 'menu observer'}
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
    $env:S8371_DASHBOARD='1'
    foreach($side in 'a','b','c','d','e','f'){
        $tag="seek$id$side"
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $env:S8435_SEEK=switch($side){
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
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" *> "$lab/dashboard-$side.log"
        if($LASTEXITCODE){throw "dashboard $tag"}
        if($env:S8435_SEEK){
            & $tv -B -u "$p/seek_report.py" $suite "$out/$run" $env:S8435_SEEK *> "$lab/seek-$side.log"
            if($LASTEXITCODE){throw "seek $tag"}
        } elseif(Test-Path "$out/$run/seek.json"){throw "unexpected traces $tag"}
    }
} finally {
    $env:S8435_SEEK=$null
    $env:S8371_DASHBOARD=$null
    $lock.Dispose()
}
```
