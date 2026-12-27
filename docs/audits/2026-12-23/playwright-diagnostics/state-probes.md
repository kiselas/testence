# S8-454 · Where the wait after the menu click went

27 December 2026 on `codex/outcome-scopes`, parent
`ef60d445568c8c352ad493108e5bb886542f1153`. Windows 11,
CPython 3.13.11, Playwright Python 1.62.0. Archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. One serial worker.
No change to the application, approved scenarios, CI or release.

## Two different workflows

Reopened [S8-311 and S8-312](click-cost.md), 128 cycles in total.
Each cycle had one trusted input, `menu/visible` and `menu/enabled`
on the new template button. The first opening of the built dashboard
was slower in both series with a frame-based presence check ahead
of the native click. Matched each host result interval to both step
ends and compared the eight pairs per series separately.
Differences below are sums in ms, frame minus ordinary.
Positive means the frame arm spent longer in this interval.

| Series | Load | Click | Visible step | Enabled step | Outside both steps after click | Whole cycle |
|---|---:|---:|---:|---:|---:|---:|
| 311 | +24.7 | +84.4 | −93.0 | +521.6 | −4.0 | +533.8 |
| 312 | +37.5 | +483.5 | −173.2 | +264.7 | −2.5 | +610.0 |

The visible step improved in 7/8 pairs each time. The enabled step
improved in 3/8 and 2/8. These are rounded step durations including
diagnostics. The data cannot establish when the button was enabled.
Keep the extra preflight out of the engine. A future [seek comparison](click-seek.md)
must include downstream readiness and the complete cycle.

The [six full modules](click-stack.md) use a different sequence.
After the initial menu click, source line 74 checks the new template
button in 23 cases. CORE-460 line 173 checks the create banquet button.
These are unbound synchronization steps. Matched the exact intent,
target, source and proof to the adjacent step and host timer. Among
144 such steps, 6 had no `wait_for_timeout`, 135 had one, one had two,
and two had three. Of 9,935.6 ms summed step time, 2,224.235 ms
(22.39%) were in that call, 7,128.818 ms in the old generic `other`
category and 511.061 ms in `input_value`. The latter two include
unclassified work and diagnostics. Do not equate any of these with
recoverable time. For the 138 line 74 observations alone the pause
calls took 2,012.735 ms of 9,324.8 ms. A breakdown of unsuccessful
probes was unavailable.

## Change and interpretation

[Engine](../../../../src/testence/engine/playwright_cdp.py)
returns the prefix mismatch count, timeout count, explicit pauses,
their elapsed host microseconds and whether Playwright's own
expectation supplied the final answer. Same locator, same schedule,
same timeout checks, no added clock reads, browser calls or retries.
Capture only after confirmation and drop on later rewrite failure.
[Secondary sessions](../../../../src/testence/engine/secondary_waits.py)
carry only validated numeric samples.

[Validation](../../../../src/testence/timing_state.py) and
[aggregation](../../../../src/testence/timing_waits.py) bound
counts by the 21-probe loop and successful host duration. Each
successful call with any intermediate mismatch or timeout is counted
once as repeated. A terminal native expectation can follow the full
prefix. Internal native observations remain unknown. Corrupt summaries
suppress the optional breakdown across the affected aggregate.
Missing samples count as unmeasured within a measured group.
Older runs keep the field absent. See the [English](../../../en/reference.md)
and [Russian](../../../ru/reference.md) reference.

## Verification so far

Compared 144 archived wait events and six combined outcomes and
renderings against the parent's reader. Each aggregate agreed with
the ordinary and aggregate-only loaders. No historical probe counters
inferred. Last run `s8295-chad-pairedcss` still has CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142 outstanding.
Ruff checked 544 files, mypy checked 159 source files and the five
changed Python files. Python 3.10 syntax and diff checks passed.
[35 controls by AST](../../../../tests/test_state_probes.py), including
late delivery, error after success, a real disabled versus absent
button, and malformed summaries. Pytest and Chromium pending under
the main laptop background limits. No fresh run ID, proof of new
counter accuracy or speed claim. Cross-check the new counters against
fresh step clocks for all successful checks of each operation before
drawing conclusions about a schedule change. Per-operation totals
include other checks of the same kind in a case.

Read-only commands from the worktree root. The first two analyses
use the same four immutable sample folders.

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
from late_field_pairs import read
from statistics import median
from menu_compare import audit
for n in (311,312):
    source=[(s,r) for s in ("a","b") for r in read(z/f"field{n}{s}/field",s=="b",compare=True)]
    assert len(source)==64
    for s,r in source:
        if n==312: audit(r)
        r["pre"]=r["click"]-r["lag"]
        r["lead"]=r["cycle"]-r["result"]-r["lag"]
        r["rest"]=r["lead"]-r["mount"]
        r["frame"]=10000-r["remaining"]
        r["unseen"]=r["click"]-r["frame"]
    for built in (True,False):
        for kind in ("fresh","repeat"):
            arms=[[r for s,r in sorted(source,key=lambda x:(x[0],x[1]["pair"])) if r["kind"]==kind and r["built"]==built and r["side"]%2==i] for i in (0,1)]
            print(n,built,kind)
            for k in ("load","afterdom","mount","rest","pre","lag","click","result","cycle","frame","unseen"):
                x,y=[[r[k] for r in a] for a in arms]
                print(k, *(round(z,1) for z in (median(x),median(y),sum(y)-sum(x))),sum(a>b for a,b in zip(x,y)))
            if built and kind=="fresh":
                print("frame","lag","click","pre","result","afterdom")
                for a in arms:print([[round(r[k]) for k in ("frame","lag","click","pre","result","afterdom")]for r in a])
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
from late_field_pairs import read
from statistics import median
from menu_compare import audit
for n in (311,312):
    source=[]
    for s in ("a","b"):
        folder=z/f"field{n}{s}/field"
        rows=read(folder,s=="b",compare=True)
        assert len(rows)==32
        events=[json.loads(line) for line in (folder/"steps/run.jsonl").read_bytes().splitlines()]
        for i,r in enumerate(rows):
            if n==312: audit(r)
            steps=events[10*i:10*i+10]
            r["visible"], r["enabled"] = [steps[j]["duration_ms"] for j in (6,9)]
            r["unbound"]=r["result"]-r["visible"]-r["enabled"]
            r["tail"]=r["lag"]+r["result"]
            source.append(r)
    for built in (True,False):
        for kind in ("fresh","repeat"):
            arms=[[r for r in source if r["kind"]==kind and r["built"]==built and r["side"]%2==i] for i in (0,1)]
            print(n,built,kind)
            for k in ("visible","enabled","unbound","tail","cycle"):
                x,y=[[r[k] for r in a] for a in arms]
                print(k,*(round(z,1) for z in (sum(x),sum(y),median(x),median(y),sum(y)-sum(x))),sum(a>b for a,b in zip(x,y)))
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
from testence.timing_aggregate import load_aggregate
from testence import timing_waits
from dashboard_report import targets
from collections import Counter
import statistics,subprocess,types
baseline="ef60d445568c8c352ad493108e5bb886542f1153"
old=types.ModuleType("testence.previous_waits")
old.__package__="testence"
source=subprocess.check_output(["git","show",baseline+":src/testence/timing_waits.py"])
exec(compile(source,"previous_waits.py","exec"),old.__dict__)
dur=[]
calls=Counter()
for name in ARCHIVES:
    run=suite/"runs"/name
    events=list(read_serial_ledger(run))
    waits=[e for e in events if e["kind"]=="test.waits"]
    assert len(waits)==24
    def read(module,events):
        outcomes=[]
        for e in events:
            obj=module.WaitOutcomes()
            obj.observe(e)
            outcomes.append(obj)
        result=module.wait_row(outcomes,complete=True)
        assert result and "state_probes" not in result
        return result,module.render_waits(result)
    for batch in [[e] for e in waits]+[waits]:
        assert read(old,batch)==read(timing_waits,batch)
    result=read(old,waits)[0]
    assert result==timing.load(run)["wait_outcomes"]==load_aggregate(run)["wait_outcomes"]
    entry=targets(events,name)
    folder=z/name.removesuffix("-pairedcss")/name
    clock=json.loads((folder/"step-clock.json").read_bytes())
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    for i,e in enumerate(ends):
        if entry.get(e["seq"],[None,None])[1]!=2: continue
        k=ends[i+1]
        start=starts[k["proof_id"],k["step"]]
        assert e["proof_id"]==k["proof_id"] and e["seq"]<start["seq"]<k["seq"]
        assert k["children"]==0 and k["status"]=="ok"
        first=e["case_id"].endswith("-460")
        assert start["source_line"]==(173 if first else 74)
        assert start["intent"]=="expect "+start["target"]+" enabled"
        assert start["target"]=="role='button' name='"+("Создать банкет" if first else "Новый шаблон")+"'"
        row=clock[i+1][-1]
        assert row.keys()<={"wait_for_timeout","other","input_value"}
        assert row["input_value"][0]==1
        n,ns,failed=row.get("wait_for_timeout",(0,0,0))
        assert not failed
        calls[n]+=1
        dur.append((first,k["duration_ms"],ns/1e6,row["other"][1]/1e6,row["input_value"][1]/1e6))
    print(name,len(waits),result["by_op"]["expect_enabled"]["ok"])
print(calls)
for values in (dur,[r for r in dur if not r[0]],[r for r in dur if r[0]]):
    print(len(values),[round(sum(v),3) for v in list(zip(*values))[1:]],statistics.median(r[1] for r in values))

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/secondary_waits.py","src/testence/timing_waits.py","src/testence/timing_state.py","tests/test_state_probes.py")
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
for f in ["src/testence/engine/playwright_cdp.py","src/testence/engine/secondary_waits.py","src/testence/timing_waits.py","src/testence/timing_state.py","tests/test_state_probes.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next serial proof on a permitted device

Run focused, full and example gates. Then follow the isolated
[pairedcss replay](click-seek.md) on a fresh stand with unique tags.
Preserve all UI assertions, independent reads, four known failing
cases, action history and the reviewed result comparison. Compare
the whole dashboard transition and observer overhead across orders.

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
$lab="$z/s454-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_state_probes.py tests/test_attribute_wait.py tests/test_visibility_probes.py tests/test_text_probes.py tests/test_wait_outcomes.py tests/test_dsl_readers.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'state controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
