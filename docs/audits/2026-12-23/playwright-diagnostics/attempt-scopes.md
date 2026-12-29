# S8-482 · Decode an attempt once and pair it in each scope

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `14c06b772dfd8928876505a6b5478e758903e3d0`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No changes to plans, claims, UI actions, CI, browser or release.

## Implementation and evidence

[Timing](../../../../src/testence/timing.py) passes the test accumulator
alongside the run accumulator to [AttemptTimes](../../../../src/testence/timing_attempts.py).
Decode worker, test identity, duration and capture classification once.
Keep separate active attempts, seen proofs and validity. A worker overlap
can invalidate the run while both test pairs remain intact. Missing or
invalid capture data still withholds the capture duration. Single scopes
render directly, including the individual [worker rows](../../../../src/testence/timing_aggregate.py).
Merging workers retains the cross-worker proof intersection check.

Compared 85 archived runs with the parent. All structured timing reports,
default rendered text and aggregate worker reports matched. The comparison
covered 104,526 reconciled events, 4,938 attempt boundaries, 2,343 test
rows and 126 ends marked for rerun. Eight overall attempt summaries were
unavailable in both revisions.

The isolated comparison starts with named boundary events, constructs the
run and test accumulators, observes their events and renders attempt rows.
Two warm pairs, 16 alternating timed pairs per archive. Every observation
matched the corresponding parent report. Sums of per-journal medians
exclude disk, reconciliation, other report work and browser execution.

| Journal | Boundaries | Parent ms | Current ms |
| --- | ---: | ---: | ---: |
| r-20261225-202752-a55b62 | 2000 | 25.6702 | 15.4459 |
| r-20261225-202943-b3043e | 2000 | 27.2150 | 20.0513 |
| Both large journals | 4000 | 52.8853 | 35.4972 |
| Six NextDish journals | 288 | 3.2358 | 1.6967 |

## Where to look next

[Six NextDish archives](reader-clock.md) each recorded four saved packs.
Total recorded capture cost ranged from 821.8 to 1045.3 ms per run.
Each pack contained ten files with screenshots disabled, no heal.json
and a positive page_settled flag. For each matching proof there was
one successful settle event in the wait summary for the entire attempt.

| Case | Median capture ms | Median settle ms | Settle range ms | Median bytes |
| --- | ---: | ---: | ---: | ---: |
| CORE-455 | 544.65 | 381.70 | 294.0–407.3 | 45237 |
| CORE-463 | 111.05 | 0.65 | 0.6–0.8 | 47222 |
| CORE-458 | 113.80 | 0.70 | 0.7–0.8 | 44420 |
| CORE-464 | 139.90 | 0.75 | 0.6–0.9 | 51024 |

The [pack assembler](../../../../src/testence/triage/pack.py) waits before
taking the ARIA snapshot. [Playwright](../../../../src/testence/engine/playwright_cdp.py)
waits for network idle. An attempt-level total cannot establish where
settle ran. The subtraction in the comparison is exploratory only. Never
infer a pack phase from it, add the wait to capture or reduce a timeout
from these data. Next measure that specific call, including a false
result, without changing order, evidence or legacy reporting.

Latest saved run `s8295-chad-pairedcss` has 20 verified cases and four
violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
CORE-455 captured in 552.3 ms and the attempt reported 376.3 ms settling.
Ruff passed on 569 files and mypy on 161 source files and four changed
files. AST counted [23 new cases](../../../../tests/test_attempt_scopes.py).
Pytest and Chromium remain pending under the primary laptop background
policy. No new UI run ID.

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
from testence import application,metrics

from testence.export import LoadedRun
from testence import controls
from collections import Counter
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85

from types import ModuleType
from testence.evidence.reconcile import _reconcile
from statistics import median
from time import perf_counter_ns
import subprocess
revision="14c06b772dfd8928876505a6b5478e758903e3d0"
def previous(name):
    old=ModuleType("testence.parent_"+name)
    old.__package__="testence"
    sys.modules[old.__name__]=old
    source=subprocess.check_output(["git","show",revision+":src/testence/"+name+".py"]).decode()
    source=source.replace("from .timing_attempts import","from .parent_timing_attempts import")
    exec(compile(source,"parent_"+name+".py","exec"),vars(old))
    return old
previous("timing_attempts")
old=previous("timing")
old_aggregate=previous("timing_aggregate")
from testence import timing_aggregate
def project(mod,rows,names):
    run=mod.AttemptTimes()
    tests={n:mod.AttemptTimes() for n in names}
    if mod is old:
        for name,event in rows:
            run.observe(event)
            tests[name].observe(event)
        return old.attempt_row([run],complete=True),[old.attempt_row([t],complete=True) for t in tests.values()]
    for name,event in rows:
        run.observe(event,per_test=tests[name])
    return run.row(complete=True),[t.row(complete=True) for t in tests.values()]
def compare(rows,names,expected):
    times=[[],[]]
    for i in range(-2,16):
        for v in (i%2,1-i%2):
            mod=(old,timing)[v]
            start=perf_counter_ns()
            result=project(mod,rows,names)
            elapsed=perf_counter_ns()-start
            assert result==expected
            del result
            if i>=0:times[v].append(elapsed/1e6)
    return list(map(median,times))
totals=Counter()
data={}
for path in paths:
    raw=metrics.read_raw_run(path)
    assert old_aggregate.aggregate(raw)==timing_aggregate.aggregate(raw)
    events,ends=_reconcile(raw,copy_events=False)
    before=old._from_reconciled(path,events,ends)
    current=timing._from_reconciled(path,events,ends)
    assert current==before and timing.render(current)==old.render(before)
    rows=[(e.get("nodeid") or e.get("test"),e) for e in events if e.get("kind") in ("test.start","test.end")]
    names=[t["test"] for t in before["by_test"]]
    totals.update(reports=1,events=len(events),boundaries=len(rows),tests=len(names),
                  unavailable=int(before["attempt_timing"] is None),retries=sum(bool(e.get("rerun")) for n,e in rows if e["kind"]=="test.end"))
    if path in groups[0] or path in groups[1]:
        expected=(before["attempt_timing"],[t["attempt_timing"] for t in before["by_test"]])
        data[path]=compare(rows,names,expected)
        print(path.name,len(rows),*(round(x,4) for x in data[path]),expected[0]["failure_capture"],flush=True)
for group in groups:
    a,b=map(sum,zip(*(data[path] for path in group)))
    print("summed medians",round(a,4),round(b,4),round(100*(1-b/a),2))
print(totals)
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
from testence import metrics
import re
from statistics import median
buckets=collections.defaultdict(list)
for tag in ARCHIVES:
    folder=suite/"runs"/tag
    events=metrics.read_raw_run(folder)
    for e in events:
        cap=e.get("failure_capture",{})
        if e.get("kind")!="test.end" or cap.get("status")!="saved":continue
        root=(folder/e["pack"]).resolve()
        assert root.is_relative_to(folder.resolve())
        sizes={f.name:f.stat().st_size for f in root.iterdir() if f.is_file() and not f.is_symlink()}
        doc=json.loads((root/"pack.json").read_text(encoding="utf-8"))
        case=re.findall(r"(?i)core[-_]?([0-9]+)",str([e.get("case_id"),e.get("nodeid"),e.get("test")]))
        key=(case[0] if case else "unknown",doc.get("page_settled")==True,doc.get("capture",{}).get("screenshot")=="disabled","heal.json" in sizes)
        waits=[r for r in events if r.get("kind")=="test.waits" and e.get("proof_id") and r.get("proof_id")==e["proof_id"]]
        assert len(waits)==1 and waits[0]["seq"]<e["seq"]
        settle=waits[0]["by_op"]["settle"]
        assert settle["n"]==1 and settle["outcomes"]["ok"]["n"]==1
        buckets[key].append((cap["duration_ms"],sum(sizes.values()),len(sizes),settle["ms"],round(cap["duration_ms"]-settle["ms"],1)))
        if key[0]=="455":print(tag,cap["duration_ms"],settle["ms"])
for k,vs in buckets.items():
    print(k,len(vs),*[tuple((min(xs),median(xs),max(xs))) for xs in zip(*vs)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_attempt_scopes.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing.py","src/testence/timing_aggregate.py","src/testence/timing_attempts.py","tests/test_attempt_scopes.py")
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
```

## Next serial proof on an authorized host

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
$lab="$z/s482-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
