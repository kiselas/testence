# S8-502 · Separate Playwright calls within a dashboard wait

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `5f1d3ebf0693e6ac736db3e5c52c6a004f464168`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
Laboratory changes only. No changes to the production engine, browser
schedule, deadline, test plans, claim IDs, NextDish application, CI or release.

## What the archive establishes

The six Chromium Headless Shell synthetic archives s8295-chy-pairedcss
through s8295-chad-pairedcss include 144 successful dashboard visibility
checks at s6 of CORE-442 through CORE-465. Include every login even if
a later assertion failed. Each heading has a unique target in its attempt
and a matching successful engine sample. Reconcile all 14,700 step
timers with the original ledger before selecting the headings.

The figures below are per-step sums of native wait_for durations in ms.
Percentiles use nearest rank. Host step duration also includes subsequent
work such as obtaining the fingerprint and must not be added to these times.

| Calls per login | Logins | Native sum | Median | p95 | Host step median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two | 26 | 5,189.755 | 205.961 | 212.002 | 218.185 |
| Three | 118 | 27,875.184 | 232.986 | 268.161 | 239.566 |
| All | 144 | 33,064.940 | 229.672 | 261.994 | 237.015 |

All six first logins were CORE-460 and used two calls, with a median of
166.214 ms. Among the remaining 20 two-call logins the median was
208.817 ms. Thirteen cases appeared in both groups across runs. Taking
the median of three-call times minus the median of two-call times for
each such case gives differences from 19.567 to 47.760 ms, with a
median of 22.320 ms. The apparent difference of 27.025 ms between
the full groups mixes application readiness, transport, driver polling
and position in the run. A later match itself can trigger another call.
These data cannot price the third call or predict a thousand-case gain.

These older archives retain the count, summed nanoseconds and exception
count of each step. They have 406 calls and 262 exceptions for s6. The
exception types, individual durations and exact spacing are unavailable.
[Earlier confirmation analysis](wait-sums.md) limits the total time
outside those calls in the engine to about 14 ms across these logins.

## Instrumentation for the next comparison

The detailed [host clock](step_clock.py) now saves native-waits.json.
It uses the original synchronous invocation and existing start and elapsed
timestamps. Each record contains offset from the step start, duration in
nanoseconds and one outcome (ok, timeout or error). No new browser reads,
command arguments, error text, locators or response contents are recorded.
The wrapper rethrows the original exception. Recording has a host cost,
so collect the same data in the plain, split and joined runs.

The [reader](native_waits.py) checks run identity, digest of step-clock.json,
all wait-bearing step addresses in order, positive non-overlapping intervals,
step bounds, exception counts and exact nanosecond totals. Each heading
must end in one success preceded only by Playwright timeouts. Its expired
calls and gaps must fit the measured probe prefix when available. That
prefix plus the last call must fit the enclosing confirmation, with a
microsecond for rounding. A heading omitted from the top five remains
in the denominator and must fit the slowest retained cutoff. The
[report](dashboard_report.py) includes the first login, the remaining
distribution and all logins by call count with per-position medians and p95.
These checks cannot establish the authenticity of consistently rewritten clocks.

The plain control uses the same detailed step clock without the DOM probe.
Split and joined keep the [existing narrowly scoped windows](dashboard-return.md)
and all previous browser and ledger checks. The new comparison requires
individual native timings in all three modes. Historical aggregates remain
readable with the archive command below. Compare elapsed time for the whole
module, median and p95, signed observation bounds and call counts. Preserve
strict locator errors, late confirmation failures, prior product violations
and the single dispatched user action. No change to production timeouts
is justified by these historical groups alone.

## Next target and remaining proof

All 1,575 native waits in 1,062 steps total 186.292 s. CORE-443 s48 and
s52 alone account for 109.732 s. A [separate experiment](presence.md)
found 99.22% of four such waits elapsed before the application heartbeat.
Among the remaining steps outside s6, 383 steps without operation.method
had only input_value and one successful wait_for. Those waits total
24.367 s. Bind them to step starts and preceding actions before suggesting
a faster locator or altering any diagnostic read.

Ruff passed on four lab files and 587 project files. Mypy passed on
162 source files and four lab files after fixing type annotations and
the fake dispatch fixture. AST counted 35 [new controls](test_native_waits.py).
The archive analysis exercised the distribution calculation on historical
step totals. The new capture path, synthetic fault controls and live
comparison are unexecuted under the primary laptop background policy.
No new run ID or speedup claim. The last archive s8295-chad-pairedcss
retains 20 verified cases and violations at CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142.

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
from step_clock_check import validate
from native_waits import distribution
cases=[]
by_calls=collections.defaultdict(list)
shapes=collections.defaultdict(Counter)
slots=collections.defaultdict(Counter)
totals=Counter()
rank=collections.defaultdict(Counter)
steps=collections.defaultdict(Counter)
for path in groups[1]:
    events=list(read_serial_ledger(path))
    clocks=json.loads((z/path.name.removesuffix("-pairedcss")/path.name/"step-clock.json").read_text())
    validate(events,clocks)
    ends={e["seq"]:e for e in events if e["kind"]=="step.end"}
    for seq,_,_,ops in clocks:
        if "wait_for" in ops:
            n,ns,failed=ops["wait_for"]
            totals.update(steps=1,calls=n,ns=ns,failed=failed)
            e=ends[seq]
            method=(e.get("operation") or {}).get("method") or "unbound"
            group=("heading" if e["step"]=="s6" else method,e["status"])
            if group[0]=="unbound":
                shapes[tuple(sorted(ops)),n,failed].update(events=1,ns=ns,calls=n)
                slots[e["step"]].update(events=1,ns=ns,calls=n)
            rank[group].update(steps=1,calls=n,ns=ns,failed=failed)
            steps[e["case_id"],e["step"],*group].update(steps=1,calls=n,ns=ns,failed=failed)
    read_steps(events,clocks,path.name,require_totals=True)
    assert len(targets(events,path.name))==48
    assert [e["seq"] for e in events if e["kind"]=="step.start" and e.get("target")==LABELS[1]]==[e["seq"] for e in events if e["kind"]=="step.start" and e["step"]=="s6"]
    by_seq={seq:(own,ops) for seq,total,own,ops in clocks}
    waits={e["proof_id"]:e for e in events if e["kind"]=="test.waits"}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    login=[e for e in events if e["kind"]=="step.end" and e["step"]=="s6"]
    assert len(login)==len(waits)==24
    for index,end in enumerate(login):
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
        by_calls[n].append(ns)
        cases.append((n,ns/1e6,own/1e6,index==0,end["case_id"],path.name))


from math import ceil
def summarise(v):
    return [round(f(v),3) for f in (min,median,lambda a:sorted(a)[ceil(len(a)*.95)-1],max,sum)]
for count in (2,3,None):
    sub=[r for r in cases if not count or r[0]==count]
    print(count,len(sub),summarise([r[1] for r in sub]),summarise([r[2] for r in sub]),"first",sum(r[3] for r in sub))
for path in groups[1]:
    sub=[r for r in cases if r[5]==path.name]
    print(path.name,Counter(r[0] for r in sub),summarise([r[1] for r in sub]))
dist={c:Counter(r[0] for r in cases if r[4]==c) for c in set(r[4] for r in cases)}
print("within-case crossover",sum(len(c)==2 for c in dist.values()))
print("first",summarise([r[1] for r in cases if r[3]]),"rest",summarise([r[1] for r in cases if not r[3]]))
print("calls",sum(r[0] for r in cases))
print("all steps",totals)
for n in (2,3):
    print(n,"excluding first",summarise([r[1] for r in cases if r[0]==n and not r[3]]))
print("first distinct cases",len({r[4] for r in cases if r[3]}))
print("within-case median differences",summarise([median(r[1] for r in cases if r[4]==c and r[0]==3)-median(r[1] for r in cases if r[4]==c and r[0]==2) for c in dist if len(dist[c])==2]))
for n,values in by_calls.items():
    print("by count",n,distribution(values))
print("first",sorted({r[4] for r in cases if r[3]}))
assert len(cases)==144 and sum(map(len,by_calls.values()))==144
assert all(not (z/path.name.removesuffix("-pairedcss")/path.name/"native-waits.json").exists() for path in groups[1])
for table,limit in [(rank,18),(steps,2)]:
    for key,c in sorted(table.items(),key=lambda x:-x[1]["ns"])[:limit]:
        print(*key,c["steps"],c["calls"],c["failed"],round(c["ns"]/1e6,2))
for table in (shapes,slots):
    for k,c in sorted(table.items(),key=lambda x:-x[1]["ns"])[:8]:print(k,c["events"],c["calls"],round(c["ns"]/1e6,2))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse((p/"test_native_waits.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("$p/dashboard_report.py","$p/native_waits.py","$p/step_clock.py","$p/test_native_waits.py")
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy lab'}
```

## Next proving command on an authorized interactive host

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
$lab="$z/visibility502-$([guid]::NewGuid().ToString('N'))"
if($env:S8371_DASHBOARD -or $env:S8375_POLL -or $env:S8386_VISIBILITY){throw 'use a fresh shell'}
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    & $tv -B -m pytest -q "$p/test_native_waits.py" "$p/test_event_clock.py" "$p/test_dashboard_windows.py" "$p/test_dashboard_samples.py" --basetemp="$lab-windows" --tb=short *> "$lab-windows.log"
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
        pwsh -NoProfile -File "$p/late_field.ps1" -Replay -ModuleMode pairedcss -ReadinessWorkers 2 -Suite $suite -RunnerPython $tv -Out $out *> "$z/field502-$tag.log"
        $rc=$LASTEXITCODE
        if($rc -ne 1 -or !(Test-Path "$out/completed.json") -or (Get-Content "$out/completed.json" -Raw |ConvertFrom-Json).pairedcss -ne 1){throw "inspect $tag exit $rc"}
        & $tv -B -u "$p/channel_module.py" $suite $z "shell:$tag" *> "$z/compare502-$tag.log"
        if($LASTEXITCODE){throw "module $tag"}
        if($mode -eq 'plain'){
            if((Test-Path "$out/$run/dashboard-clock.json") -or (Test-Path "$out/$run/visibility-clock.json")){throw 'unexpected probe'}
        }
        & $tv -B -u "$p/dashboard_report.py" $suite "$out/$run" $mode *> "$z/report502-$tag.log"
        if($LASTEXITCODE){throw "observer $tag"}
    }
} finally {
    $env:S8371_DASHBOARD=$null
    $env:S8386_VISIBILITY=$null
    $lock.Dispose()
}
```
