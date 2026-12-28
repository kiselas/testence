# S8-490 · Validate each dashboard wait against its own ledger sample

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `56b01b09ddb8aa8f09104a266343b77491a08c27`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
Lab only. No changes to the runtime, Playwright, test plan, CI or release.

## Why the per-test total is insufficient

The [dashboard comparison](dashboard_report.py) already reconciles
the step clock, browser sample, probe schedule and whole-attempt totals.
A test may wait for other elements too. Its totals can cover an incorrect
duration reported for the heading. The experiment now requires the
heading address to occur exactly at s6. When the saved list contains
that call, compare all three recorded probe values to the experimental
clock, including elapsed microseconds. Require a strict successful
entry. Validate that the native calls fit in the confirmation interval
and the confirmation fits in the engine time, accounting for rounding.
A changed probe total invalidates the run even when the aggregate fits.

Faster responses may fall out of the top five. Discarding these would
bias a latency comparison. Keep every heading in the denominator, reporting
`heading_samples` and `outside_top_five` separately. An absent sample
is possible only beyond five calls and if native duration and elapsed
probe time can both fit under the last retained time. There is no
individual ledger confirmation for those omitted calls. The other
clock and aggregate checks still apply. These checks cannot identify
a fabricated set of mutually consistent clocks.

## Verification and remaining proof

Read the six S8-295 paired CSS archives using the same serial ledger
reader as the lab and validated the complete step clocks. Matched 144
headings with 144 saved calls, 26 with two native waits and 118 with
three. All confirmation intervals enclosed the native measurements.
The smallest observed confirmation margin was 55.1 microseconds.
[Timing breakdown](wait-sums.md). These historical samples do not
contain visibility probe arrays, so they cannot prove the new equality
check. No timing improvement claimed.

Ruff passed on the two lab files and 577 project files. Mypy passed on
162 source files in src and scripts. AST counted [28 new controls](test_dashboard_samples.py).
Pytest, synthetic damage and browser checks remain unexecuted under the
primary laptop background policy. No new run ID. Last archive
`s8295-chad-pairedcss` has 20 verified cases and violations at
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Reproduce from D:/Projects/testence-s873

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
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import read_serial_ledger
from dashboard_report import heading_entry,targets,LABELS
from poll_context import read_steps
from statistics import median
from collections import Counter
cases=[]
for path in groups[1]:
    events=list(read_serial_ledger(path))
    clocks=json.loads((z/path.name.removesuffix("-pairedcss")/path.name/"step-clock.json").read_text())
    read_steps(events,clocks,path.name,require_totals=True)
    assert len(targets(events,path.name))==48
    assert [e["seq"] for e in events if e["kind"]=="step.start" and e.get("target")==LABELS[1]]==[e["seq"] for e in events if e["kind"]=="step.start" and e["step"]=="s6"]
    by_seq={seq:(own,ops) for seq,total,own,ops in clocks}
    waits={e["proof_id"]:e for e in events if e["kind"]=="test.waits"}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    login=[e for e in events if e["kind"]=="step.end" and e["step"]=="s6"]
    assert len(login)==len(waits)==24
    for end in login:
        assert end["status"]=="ok" and not end["children"]
        start=starts[end["proof_id"],"s6"]
        assert start["intent"]=="expect "+start["target"]+" visible"
        own,ops=by_seq[end["seq"]]
        n,ns,failed=ops["wait_for"]
        assert n==1+failed
        wait=waits[end["proof_id"]]
        peaks=[r for r in wait["top"] if r["op"]=="expect_visible" and r["detail"]==start["target"]]
        assert len(peaks)==1 and peaks[0]["ok"] is True
        assert sum(1 for (proof,s),a in starts.items() if proof==end["proof_id"] and a.get("target")==start["target"])==1
        candidate=peaks[0] if peaks else {}
        assert heading_entry(wait,ns) is candidate
        assert 'visibility_probes' not in candidate
        confirmation=candidate.get("confirmation")
        elapsed=confirmation[0]-confirmation[1]/1000 if confirmation else None
        assert abs(elapsed-candidate["ms"])<=0.1 and elapsed>=ns/1e6
        cases.append((n,ns/1e6,candidate.get("ms"),elapsed,own/1e6))
print(len(cases),Counter((n,m is not None,c is not None) for n,t,m,c,h in cases))
for n in sorted(set(r[0] for r in cases)):
    sub=[r for r in cases if r[0]==n]
    print(n,len(sub))
    for label,values in (("native",[t for _,t,m,c,h in sub]),("host-native",[h-t for _,t,m,c,h in sub]),("engine-native",[m-t for _,t,m,c,h in sub if m is not None]),("confirm-native",[c-t for _,t,m,c,h in sub if c is not None])):
        if values:print(label,len(values),*(round(f(values),4) for f in (min,median,max,sum)))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_dashboard_samples.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/dashboard_report.py","$p/test_dashboard_samples.py")
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'lint lab'}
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

## Next serial proof on an authorized host

Use a fresh shell and the isolated synthetic NextDish setup described
in [the comparison protocol](visibility-probes.md). Preserve its
original workload and error checks. Save the first differing step and
the exact report under `$z`. Each measured module must account for all
24 headings, including the first one. Compare p95 and full module time
alongside [signed return latency](dashboard-return.md) and native calls.
Keep the existing production schedule pending independent regression.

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
$env:PYTHONPATH="$fw/src"
$lab="$z/visibility386-$([guid]::NewGuid().ToString('N'))"
if($env:S8371_DASHBOARD -or $env:S8375_POLL -or $env:S8386_VISIBILITY){throw 'use a fresh shell'}
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_dashboard_windows.py" "$p/test_dashboard_samples.py" --basetemp="$lab-windows" --tb=short *> "$lab-windows.log"
    if($LASTEXITCODE){throw 'dashboard windows'}
    & $tv -B -m pytest -q tests/test_visibility_probes.py tests/test_release_corpus.py tests/test_wait_deadlines.py tests/test_expect_text.py tests/test_playwright_wait.py tests/test_text_wait_budget.py tests/test_ui_headings.py --basetemp="$lab-pytest" --tb=short *> "$lab-pytest.log"
    if($LASTEXITCODE){throw 'visibility regression'}
    & $tv -B -u bench/assertion_latency.py *> "$lab-latency.log"
    if($LASTEXITCODE){throw 'latency controls'}
    $env:TESTENCE_BROWSER_CHANNEL='chromium-headless-shell'
    & $tv -B -u "$p/dashboard_lab.py" $lab *> "$lab.log"
    if($LASTEXITCODE){throw 'browser controls'}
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
    $arms=[ordered]@{ao='plain';ap='split';aq='joined';ar='joined';'as'='split';at='plain'}
    foreach($tag in $arms.Keys){
        $out="$z/s8295-ch$tag"
        $run="s8295-ch$tag-pairedcss"
        if((Test-Path $out) -or (Test-Path "$suite/runs/$run")){throw 'choose unused tags'}
        $mode=$arms[$tag]
        $env:S8371_DASHBOARD=if($mode -ne 'plain'){'1'}else{$null}
        $env:S8386_VISIBILITY=if($mode -ne 'plain'){$mode}else{$null}
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field386-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare386-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        if($mode -eq 'plain'){
            if((Test-Path "$out/$run/dashboard-clock.json") -or (Test-Path "$out/$run/visibility-clock.json")){throw 'unexpected probe'}
            continue
        }
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" $mode *> "$z/report386-$tag.log"
        if($LASTEXITCODE){throw "observer $tag"}
    }
} finally {
    $env:S8371_DASHBOARD=$null
    $env:S8386_VISIBILITY=$null
    $lock.Dispose()
}
```
