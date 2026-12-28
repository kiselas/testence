# S8-455 · Pace visible field checks from the start of each read

27 December 2026. Parent `c9379a566c26f6b359516ef50f849d55cd06d084`
on `codex/outcome-scopes`. Windows 11, CPython 3.13.11, Playwright
Python 1.62.0, NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No NextDish, CI, test plan, expected value or release changes.

## Where the calls went

Joined [six serial archives](field-sample.md) by step sequence, proof
and assertion. The 2,398 pauses in 12 failed CORE-463 grouped checks
took 106,941.701 ms. Those waits preserve an opportunity for all fields
to match before the deadline. The 356 pauses in successful steps cost
6,949.551 ms. Of those, 143 followed menu clicks, 56 occurred in
bound enabled checks and 157 occurred in bound field checks.

| Field pauses per check | Checks | evaluate_all calls | evaluate_all ms | Pause ms | Whole step ms |
|---|---:|---:|---:|---:|---:|
| 0 | 534 | 534 | 2,285.191 | 0 | 4,339.7 |
| 1 | 12 | 24 | 136.288 | 271.971 | 474.8 |
| 2 | 54 | 162 | 1,126.085 | 2,530.855 | 4,116.4 |
| 3 | 11 | 44 | 157.745 | 832.985 | 1,037.8 |
| 4 | 1 | 5 | 23.739 | 109.451 | 138.8 |

Each of 13 assertions needed further reads in every run.
All IDs start with `banquets.ru.core-`. The recorded locations in
`test_banquet_template.py` point to helper calls, not individual fields.

| Case and suffix | Step | Source |
|---|---|---:|
| 447.updatedprice, 447.changedprice | s47, s88 | 337, 355 |
| 449.back, 450.quantity | s71, s49 | 577, 611 |
| 464.w1280.plus, reload, reset | s41, s52, s57 | 1042 |
| 464.w390.plus, reload, reset | s64, s75, s80 | 1042 |
| 464.w320.plus, reload, reset | s87, s98, s103 | 1042 |

The first six gaps are 15 ms each. Summing the smaller of all recorded
evaluation time and 15 ms × misses per step gives 1,276.328 ms.
This deliberately includes successful reads because only step totals
exist. It bounds the portion of those recorded evaluation intervals
that could overlap the scheduled gaps at unchanged read counts.
It cannot predict actual savings. New polls can land before a change,
triggering extra work. System timers can overshoot. The archived runs
also predate the combined fingerprint.

## Implementation and verification

[Playwright engine](../../../../src/testence/engine/playwright_cdp.py)
deducts the current snapshot cost from the current gap only. A 6 ms
read in the first interval leaves 9 ms. A 20 ms read in that interval
permits another fresh observation immediately. No negative carry,
extra input, shorter deadline or discarded visibility predicate.
Keep Playwright's own timer for positive delays. In the installed
`_impl/_frame.py` this dispatches waitForTimeout. The pinned driver
races the timer against page and frame lifetime. Local sleep would
need equivalent event handling. The host still rejects late replies.
As before, evaluate_all itself has no timeout and can return late.

[State counters](../../../../src/testence/timing_state.py) now
include visible fields. The [secondary browser](../../../../src/testence/engine/secondary_waits.py)
and [report](../../../../src/testence/timing_waits.py) preserve this
distinct path through aggregation. It can take more than 21 samples,
never delegates to a native expectation and cannot label an evaluation
exception as an intermediate timeout. Reconcile both paths against
one expect_value success count and duration. See the [English](../../../en/reference.md)
and [Russian](../../../ru/reference.md) reference.

Compared 144 old wait events and six combined outcomes and text
renderings against the parent's reader. All matched, including
ordinary and aggregate-only loading of the six outcomes. Last archive
`s8295-chad-pairedcss` has outstanding CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. Ruff checked 546 files, mypy checked
159 source files and seven changed files. Used explicit package bases
with MYPYPATH for src and bench. Python 3.10 syntax, command parsing
and diff checks passed. [28 cases counted by AST](../../../../tests/test_field_pacing.py).
No new run ID, pytest or Chromium measurement under the main laptop
background limits. No regression or end-to-end speed claim.

Read-only analysis and static checks from the worktree root.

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
from testence.evidence import read_serial_ledger
from dashboard_report import targets
from collections import Counter,defaultdict
from statistics import median
from math import ceil
data=defaultdict(list)
for name in ARCHIVES:
    run=suite/"runs"/name
    events=list(read_serial_ledger(run))
    entry=targets(events,name)
    folder=z/name.removesuffix("-pairedcss")/name
    clock=json.loads((folder/"step-clock.json").read_bytes())
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    for i,e in enumerate(ends):
        row=clock[i][-1]
        if "wait_for_timeout" not in row:continue
        n,ns,failed=row["wait_for_timeout"]
        start=starts[e["proof_id"],e["step"]]
        method=(e.get("operation") or {}).get("method")
        after_menu=entry.get(ends[i-1]["seq"],[None,None])[1]==2
        if after_menu:method="menu"
        elif not method:method=(start["intent"].split()[0],start["source_line"])
        data[(e["status"],method)].append((n,ns/1e6,failed,e["duration_ms"],clock[i][2]/1e6))
for key,rows in data.items():
    a,b,c,d,e=zip(*rows)
    single=sorted(r[1] for r in rows if r[0]==1)
    print(key,len(rows),sum(a),round(sum(b),3),sum(c),round(sum(d),3),round(sum(e),3),Counter(a).most_common(4),len(single),[round(x,3) for x in (min(single),median(single),single[ceil(.95*len(single))-1],max(single))] if single else None)
print("totals",[(s,len(a),sum(x[0] for x in a),round(sum(x[1] for x in a),2)) for s in set(k[0] for k in data) if (a:=[x for (kind,m),arr in data.items() if kind==s for x in arr])])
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
from testence.assurance import ui_steps
from collections import Counter,defaultdict
overall=Counter()
per_kind=defaultdict(Counter)
lines=Counter()
for label in "y z aa ab ac ad".split():
    name="s8295-ch"+label
    run=name+"-pairedcss"
    clock=json.loads((z/name/run/"step-clock.json").read_text())
    with (suite/"runs"/run/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    proofs=defaultdict(list)
    for e in events:
        if e.get("proof_id"):proofs[e["proof_id"]].append(e)
    steps={proof:ui_steps(rows) for proof,rows in proofs.items()}
    bound={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="assertion" and e.get("step") and e.get("oracle_kind")=="ui"}
    local=Counter()
    for e,r in zip(ends,clock):
        if (e.get("operation") or {}).get("method")!="expect_value":continue
        obs=bound[e["proof_id"],e["step"]]
        start=steps[e["proof_id"]][obs["assertion_id"]]
        assert start["step"]==e["step"] and obs["outcome"]=="passed" and obs["actual"]["visible"] is True
        assert e["status"]=="ok" and e["children"]==0 and e["fingerprint"]["text"]==""
        row=Counter(steps=1,ms=e["duration_ms"])
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row["errors"]+=error
        n=row["wait_for_timeout"]
        assert row["evaluate_all"]==n+1 and not row["errors"] and n<=6
        if n:lines[(start["source_line"],obs["assertion_id"],e["step"])]+=1
        row["overlap_limit"] = min(15*n,row["evaluate_all_ms"])
        per_kind[n].update(row)
        local.update(row)
    overall.update(local)
for k,c in [*sorted(per_kind.items()),("all",overall)]:
    print(k,{a:round(b,3) for a,b in c.items()})
print(lines)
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
baseline="c9379a566c26f6b359516ef50f849d55cd06d084"
old=types.ModuleType("testence.previous_waits")
old.__package__="testence"
prior_state=types.ModuleType("testence.previous_state")
prior_state.__package__="testence"
state_source=subprocess.check_output(["git","show",baseline+":src/testence/timing_state.py"])
exec(compile(state_source,"previous_state.py","exec"),prior_state.__dict__)
source=subprocess.check_output(["git","show",baseline+":src/testence/timing_waits.py"])
exec(compile(source,"previous_waits.py","exec"),old.__dict__)
old.timing_state=prior_state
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
    print(name,len(waits),result["by_op"]["expect_value"]["ok"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/secondary_waits.py","src/testence/timing_waits.py","src/testence/timing_state.py","bench/field_sample.py","bench/field_pacing.py","tests/test_field_pacing.py")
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
$env:MYPYPATH="$fw/src"
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --explicit-package-bases --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["src/testence/engine/playwright_cdp.py","src/testence/engine/secondary_waits.py","src/testence/timing_waits.py","src/testence/timing_state.py","bench/field_sample.py","bench/field_pacing.py","tests/test_field_pacing.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next serial proof on a permitted device

[Paired experiment](../../../../bench/field_pacing.py) uses the same
[bound action](../../../../bench/field_sample.py) and counters in both
arms. Only the gap calculation changes. Eight alternating ABBA/BAAB
blocks per delay. Compare medians, p95, snapshots, pauses and time to
confirmation at 0, 10, 18, 28, 40, 52, 80, 150 and 290 ms updates.
Review any additional calls, tail regressions or changed diagnostics.
Repeat on the [isolated module](click-seek.md), preserving each UI
and independent data check, including the clipped quantity control.
Reconcile all 105 expect_value operations per archive before using
their totals. The 102 bound checks are only part of that group.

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
$lab="$z/s455-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_field_pacing.py tests/test_field_sample.py tests/test_ui_values.py tests/test_state_probes.py tests/test_state_budget.py tests/test_wait_outcomes.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'field controls'}
    & $tv -B -m bench.field_pacing > "$lab/pacing.jsonl" 2> "$lab/pacing.err"
    if($LASTEXITCODE){throw 'pacing'}
    & $tv -B -m bench.field_sample > "$lab/sample.json" 2> "$lab/sample.err"
    if($LASTEXITCODE){throw 'sample'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
