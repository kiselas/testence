# S8-435 · Inside the first locator search for a menu click

Parent `e7cb9bd83b7a7898227e0822e7c905ac4bb7776c` on
`codex/outcome-scopes`. 27 December 2026. Windows 11, Python 3.13.11,
Node 22.22.0, Playwright 1.62.0. Archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. One serial worker.
Local experiment only. Installed Playwright, shipped engine, NextDish,
test plans and CI unchanged. No release.

## How large is the interval?

Read six [archived runs](step-changes.md), IDs
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Joined 618 Testence clicks per
run to host and driver times. Isolated 24 first entries into the menu
per run using [reviewed step identities](dashboard-clock.md). CORE-460
and CORE-455 use s10, the other cases use s8. A 25th click on the same
CSS target, CORE-463 s48, belongs to another transition. Two other
mentions of the link in CORE-455 are not clicks. Each selected entry
had exactly one pointer attempt and one input. All times in ms.

| Position | n | Host click sum | Before first attempt | Median before | p95 before | 170–<270 | 270–<770 | ≥770 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| First, always CORE-460 | 6 | 3,874.020 | 3,698.618 | 629.316 | 859.146 | 0 | 3 | 3 |
| Subsequent | 138 | 37,234.097 | 32,339.513 | 234.096 | 274.516 | 130 | 8 | 0 |

Together 36,038.131 of 41,108.117 ms (87.67%) elapsed before the
first attempt. No archived driver callback markers exist. Elapsed
duration cannot establish the number of polls, cause or savings.
The network summary reports counts and status without mount times.
Order and the specific first case are confounded.

Separate evidence from [S8-311](click-cost.md), full Chromium, ordinary
click arm only. Eight samples per synthetic mount delay. Median time
from DOM insertion to trusted click was 50.2, 67.2, 89.8, 103.35, 511.1
and 289.55 ms at nominal 0, 60, 150, 240, 340 and 570 ms. At 340 ms the
range was 39.8–529.1 ms. The dashboard and this fixture use different
documents and browser channels. Do not combine their totals.

## Hypothesis and implementation

The pinned coreBundle.js SHA-256 is
`3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.
Lines 23446–23536 implement the outer lookup loop. Its callback performs
navigation and locator handler prechecks (22045), resolves the selector,
then hands off to the pointer action. The pointer action has a separate
retry loop (19778). The first attempt is logged before actionability checks.

* [The click observer](click_watch.mjs) optionally loads [the seek probe](seek_watch.mjs)
  in an isolated driver. [The Python probe](click_probe.py) sets this option
  only for a named experiment. The [local plugin](bundle_plugin.py) requires
  pairedcss, the dashboard observer and the existing channel controls.
  Scope is the main frame at the pinned dashboard URL or the exact local
  fixture page, one literal CSS link per scope. The report rejects extra
  or missing commands, including an unexpected second visit to that URL.
* Native delays at a budget of at least 2,500 ms are 20, 50, 100, 100,
  500 ms with the last repeated. The denser arm inserts observations at
  cumulative nominal 120, 370, 470, 570 and 670 ms, keeping 170, 270,
  770 and the final interval. Below 2,500 down to 500 ms only the 120 ms
  observation is inserted. Callback time and scheduling shift these
  positions. No separate wait, replay, forced click or timeout increase.
  No change to the pointer retry loop. The altered outer loop can also
  encounter detachment or ambiguity. Discard changed action histories.
* [The report](seek_report.py) requires the actual native and supplied
  delay lists, matching timeout metadata, command IDs, begin/end marks,
  exactly one precheck per lookup and a successful final callback.
  Setup, measured prechecks, gaps and remaining callback time sum to
  the pre-attempt interval. The residual includes selector work, browser
  exchanges and handoff. CPU covers the driver process during the click.
  Requested delays are shown separately from observed gaps.
* Conditional estimate only. Assume the trusted event occurs between the
  logged input and done, and equal clock rates. Subtract the renderer's
  geometry-to-click duration from both ends, allowing ±2 ms. Only when
  this entire range fits between two callbacks report `next_floor`, the
  minimum time until the next callback. A null result means no attribution.
  This cannot prove continuous readiness or predict a faster click.
* SwarmLift text review 51 raised overwritten attempt markers, an
  unrecognized delay list and async callback assumptions. Preserve the
  first attempt, check eligibility, require both receipts and reject
  repeated attempts. Verified both wrapped functions are async and the
  exact non-trial retry log against the installed bundle. The side
  listeners add microtasks. Compare observer overhead separately.

## Performed from D:/Projects/testence-s873

Inputs under `$suite/runs/<run>/run.jsonl`, `$z/<run without -pairedcss>/<run>/`
(click-host.json and click-driver.json) and `$z/frame311-a/{a,b}/samples.json`.
Last run inspected `s8295-chad-pairedcss`. Node parsed both observers.
Ruff passed on 516 project and five lab files. Mypy passed on 156
project and five lab files after annotating click IDs and the test pair,
including the pinned suite on MYPYPATH and using an explicit stand module
import. Counted 53 [receipt controls](test_seek_report.py) by AST.
No new pytest, driver or browser run under the main laptop background
rules. No live result for the new schedule or verified speedup.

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
$file='.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js'
(Get-FileHash $file).Hash
$src=Get-Content $file
$src[19777..19796]; $src[19913..19942]; $src[23444..23473]; $src[23489..23535]
Select-String -Path $file -Pattern 'async performActionPreChecks\(' -Context 0,10 | Select-Object -First 1
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,hashlib,math
path=Path(".venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js")
print(hashlib.sha256(path.read_bytes()).hexdigest())
tree=ast.parse((p/"test_seek_report.py").read_text())
print(sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/seek_report.py","$p/seek_lab.py","$p/test_seek_report.py","$p/click_probe.py","$p/bundle_plugin.py")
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
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
from testence.evidence import read_serial_ledger
from click_compare import receipts
from dashboard_report import targets,LABELS
from statistics import median
from math import ceil
data=[]
for name in ARCHIVES:
    events=list(read_serial_ledger(suite/"runs"/name))
    expected=targets(events,name)
    menu=[e for e in events if e["kind"]=="step.start" and e.get("target")==LABELS[2]]
    other=[(e["case_id"],e["step"]) for e in menu if e["seq"]+1 not in expected and (e.get("operation") or {}).get("method")=="click"]
    assert other==[("banquets.ru.core-463","s48")]
    folder=z/name.removesuffix("-pairedcss")/name
    phases,steps=receipts(folder,events)
    rows=[]
    for (c,m),e in zip(phases,steps,strict=True):
        if e["seq"] not in expected: continue
        assert m["attempt"]==m["input"]==1 and not m["retry"]
        rows.append((c["seek"]/1e6,c.total()/1e6))
    assert len(rows)==24
    data.append(rows)
for tag,group in [("first",[r[0] for r in data]),("rest",[t for r in data for t in r[1:]])]:
    seek,host=zip(*group,strict=True)
    print(tag,len(group),[round(x,3) for x in [sum(host),sum(seek),median(seek),sorted(seek)[ceil(len(group)*.95)-1]]])
    print("seek bins", [sum(a<=x<b for x in seek) for a,b in [(0,170),(170,270),(270,770),(770,1e6)]])
baseline=[]
for tag in ("a","b"):
    rows=json.loads((z/"frame311-a"/tag/"samples.json").read_bytes())
    assert len(rows)==60
    baseline.extend(r for r in rows if type(r["mode"]) is int and r["preflight"] is False)
for delay in (0,60,150,240,340,570):
    times=[r["lag_ms"] for r in baseline if r["mode"]==delay]
    assert len(times)==8
    print(delay,round(median(times),2),round(min(times),2),round(max(times),2))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof in a fresh PowerShell on an available test host

[Fixture](seek_lab.py) runs four serial arms with one warmup, twelve
delays, six adverse cases and delayed enablement per arm. Require one
trusted input on success, none for hidden, covered, disabled, absent
or delayed duplicate, and a failed visible result for the broken link.
Keep claim banquets and assertion state. Preserve each arm's samples.json,
steps/run.jsonl, click-host.json, click-driver.json and seek.json.

Then run the six field arms in order. The outer two measure the cost
of adding the seek observer. Match [the original field gates](dashboard-clock.md)
including 1,063 observations, 408 oracles, 1,783 operations and first
violations CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No inference from exit code alone. Keep `$lab` logs and the field JSON
files under `$out/$run`. Compare first and later positions separately,
including module duration, DOM lag, p95, driver CPU and number of polls.
A missed defect or extra input rejects the candidate. Keep the current
default until fresh paired evidence and the project checks are available.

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
$lab="$z/s435-$id"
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
