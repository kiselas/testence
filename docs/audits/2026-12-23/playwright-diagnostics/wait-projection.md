# S8-481 · Project validated waits without copying per-test counters

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `5e76e028d85198dd5fde90094650a75ac8c10438`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
Offline reporting only. No UI, claim, assertion, plan, CI or release changes.

## Decision

[wait_row](../../../../src/testence/timing_waits.py) builds a fresh result
from a single validated accumulator in a built-in list or tuple. It still
rejects incomplete or invalid input. Larger collections and iterators merge
as they are read. Looking ahead could change the current item before its
counters were copied. An invalid optional partition stays unavailable in
either order. Empty counters need no updates.

An alternative tracked [failed grouped steps](failed-groups.md) on the first
pass, even for journals without such failures. In two comparisons the large
reports got slower. The first comparison of that change alone gave 830.21
to 870.49 ms for the large pair and 353.84 to 331.08 ms for NextDish.
The second rotated three variants over one warm and six timed passes each
per journal. All returned the same data. The figures sum per-journal medians
of the full timing projection from reconciled events, excluding disk reads.

| Corpus | Parent ms | Wait change only ms | Both changes ms |
| --- | ---: | ---: | ---: |
| Two 1,000-case journals | 728.59 | 686.49 | 795.25 |
| Six NextDish journals | 361.88 | 359.07 | 329.86 |

Kept only the wait change. The observed 5.78% and 0.78% differences are
noisy. Some individual journals got slower. The discarded streaming diff is
local at `$z/s481-candidate/stream.patch`, SHA256
`609F9EA7972585D7BBF4133EA2100EC5FBB7FB06BABD4F45D07EC443943914D6`.

## Final archive comparison

All 85 report objects and their default text compared equal to the parent
across 104,526 reconciled events, 2,400 wait events and 2,343 test rows.
The command below also isolates wait projection for the eight main runs.
It checks each per-test row and the combined result against the parent.
Two warm pairs, twelve timed pairs in alternating order. Counter creations
inside timing_waits are counted separately from timing. No timing threshold
for correctness and no estimate of browser execution speed.

| Archived run | Parent ms | Current ms | Counter calls before / after |
| --- | ---: | ---: | ---: |
| r-20261225-202752-a55b62 | 58.912 | 37.839 | 8008 / 8 |
| r-20261225-202943-b3043e | 63.577 | 44.815 | 8008 / 8 |
| s8295-chy-pairedcss | 2.586 | 2.171 | 200 / 8 |
| s8295-chz-pairedcss | 2.489 | 1.739 | 200 / 8 |
| s8295-chaa-pairedcss | 2.123 | 2.193 | 200 / 8 |
| s8295-chab-pairedcss | 2.252 | 1.920 | 200 / 8 |
| s8295-chac-pairedcss | 2.282 | 1.905 | 200 / 8 |
| s8295-chad-pairedcss | 2.128 | 1.696 | 200 / 8 |

Summed medians went from 122.489 to 82.654 ms on the large pair and
13.861 to 11.624 ms on [NextDish](reader-clock.md). Latest saved run
`s8295-chad-pairedcss` still has 20 verified cases and four violations at
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. The saved
CORE-463 leaf at controller seq 5093 lasted 10,008.4 ms.

Ruff passed on 568 files. Mypy passed on 161 source files and both
changed Python files. AST counted [12 new cases](../../../../tests/test_wait_projection.py).
Pytest and Chromium remain pending under the primary laptop background
policy. No new run ID. Next measure redundant work when recording the same
attempt in the overall summary and in an individual test.

## Reproduce the final comparison in D:/Projects/testence-s873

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
revision="5e76e028d85198dd5fde90094650a75ac8c10438"
def previous(name):
    old=ModuleType("testence.parent_"+name)
    old.__package__="testence"
    sys.modules[old.__name__]=old
    source=subprocess.check_output(["git","show",revision+":src/testence/"+name+".py"]).decode()
    source=source.replace("from .timing_groups import", "from .parent_timing_groups import")
    if name=="timing":
        source=source.replace("from .timing_waits import","from .parent_timing_waits import")
    exec(compile(source,"parent_"+name+".py","exec"),vars(old))
    return old
previous("timing_groups")
previous("timing_waits")
old=previous("timing")
from testence import timing_waits
from unittest.mock import patch
def project(mod,samples):
    return [mod.wait_row([s],complete=True) for s in samples],mod.wait_row(iter(samples),complete=True)
def allocations(mod,samples):
    n=0
    def track(*args,**kwargs):
        nonlocal n
        n+=1
        return Counter(*args,**kwargs)
    with patch.dict(mod.wait_row.__globals__,Counter=track):
        project(mod,samples)
    return n
def compare(samples,expected):
    times=[[],[]]
    for i in range(-2,12):
        for v in (i%2,1-i%2):
            mod=(old,timing)[v]
            start=perf_counter_ns()
            result=project(mod,samples)
            elapsed=perf_counter_ns()-start
            assert result==expected
            del result
            if i>=0:times[v].append(elapsed/1e6)
    return [*map(median,times),*(allocations(m,samples) for m in (old,timing))]
totals=Counter()
data={}
for path in paths:
    events,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
    before=old._from_reconciled(path,events,ends)
    current=timing._from_reconciled(path,events,ends)
    assert current==before and timing.render(current)==old.render(before)
    waits=[e for e in events if e.get("kind")=="test.waits"]
    totals.update(reports=1,events=len(events),waits=len(waits),tests=len(before["by_test"]))
    if path in groups[0] or path in groups[1]:
        by_name={t["test"]:timing_waits.WaitOutcomes() for t in before["by_test"]}
        for e in waits:
            by_name[e.get("nodeid") or e["test"]].observe(e)
        expected=([t["wait_outcomes"] for t in before["by_test"]],before["wait_outcomes"])
        data[path]=compare(list(by_name.values()),expected)
        print(path.name,len(by_name),*(round(x,3) for x in data[path]),flush=True)
for group in groups:
    a,b,c,d=map(sum,zip(*(data[path] for path in group)))
    print("summed medians",round(a,3),round(b,3),round(100*(1-b/a),2),c,d)
print(totals)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_wait_projection.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_waits.py","tests/test_wait_projection.py")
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
$lab="$z/s481-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
