# S8-448 · Skip a redundant chronological sort

27 December 2026 on Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `64eb0b4`, synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser,
change to application, claims, retry policy, verification rules or CI.

## Decision

The [reader](../../../../src/testence/evidence/reader.py) checks for
nondecreasing (ts, seq) pairs during the existing integrity pass for
a single ledger requested in chronological order. Equal pairs retain
physical order. Only built-in strings and integers qualify. A clock
reversal, missing field, noncanonical type or any recorded damage still
takes the stable sort. Damage events can be stamped earlier than the
input and are appended after inspection. Worker ledgers always merge.
The sort returns already typed values directly and otherwise preserves
the prior string and integer conversions.

The serial review and pytest shard readers still return physical order.
Keep manifest checks, event uniqueness and assertion validation on the
entire stream even after the first inversion. The [18 new cases](../../../../tests/test_reader_order.py)
cover equal keys, reversed clocks and sequences, missing and legacy
fields, a torn tail, bad manifest, duplicate ID and interleaving workers.

Earlier profiling showed JSONL decoding was expensive. A discarded
prototype reused up to 64 ordered key tuples per parse without sharing
mutable values. Two alternating blocks per archive saved 1.65% on scale
but lost 2.66% on NextDish. Reverted the prototype. The standard parser
and both versions of that experiment produced matching reserialized
records against independent line-by-line json.loads. No kernel changes.

## Archive results

Two four-worker runs of 1,000 cases each, `r-20261225-202752-a55b62`
and `r-20261225-202943-b3043e`. Each required moving 27,045 of 27,047
events. The six [NextDish archives](ledger-ranges.md) contained 7,149
events each, all already ordered. Across these 96,988 events both
readers returned the same sequence. JSON and rendered timing reports
including workload checks matched for each paired read. Last archive
`s8295-chad-pairedcss` retains CORE-455 s131, CORE-463 s45, CORE-458
s82 and CORE-464 s142. No new evidence of product behavior.

Two passes in separate processes, reversing archive and initial arm
order. Timings exclude terminal rendering, JSON serialization and
browser execution. Times below are sums in ms.
Validation and ordering use already decoded events with the same object
identities checked afterwards. Full loads go from disk through timing.load.

| Scope | Group | Direction | Parent ms | Candidate ms | Faster blocks |
| --- | --- | --- | ---: | ---: | ---: |
| Validation and ordering | Four workers | Forward | 1219.195 | 1262.652 | 6/12 |
| Validation and ordering | Four workers | Reverse | 1132.115 | 1043.383 | 5/12 |
| Validation and ordering | NextDish | Forward | 980.751 | 768.901 | 36/36 |
| Validation and ordering | NextDish | Reverse | 740.613 | 566.645 | 36/36 |
| Full load | Four workers | Forward | 5671.623 | 5695.655 | 1/2 |
| Full load | Four workers | Reverse | 5824.693 | 5624.804 | 2/2 |
| Full load | NextDish | Forward | 4037.913 | 3964.716 | 3/6 |
| Full load | NextDish | Reverse | 3892.720 | 3965.982 | 1/6 |

The repeatable gain was 22.41% on the NextDish validation and ordering
stage, about 2.68 ms per archive load. Full NextDish loads differed by
0.065 ms in total. Four-worker full loads saved 1.53% in aggregate,
with the direction changing between passes. No stable parallel gain
established. Load, imports, file caches and garbage collection varied.
Next measure the cost of repeatedly loading the same run across commands.
Any reuse must remain bound to the exact input and preserve damage checks.

## Verification

Ruff checked formatting and lint on 534 files. Mypy passed on 157
source and script files and the two changed files. Python 3.10 syntax
and diff checks passed. AST counted the new cases. No pytest execution
or independent review. Console only. Run at the worktree root.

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
$savedDirection=$env:TESTENCE_ORDER_REVERSE
# Reproduce each direction in its own Python process.
foreach($reverse in @('no','yes')){
$env:TESTENCE_ORDER_REVERSE=$reverse
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.writer import ledger_paths
from types import ModuleType
import subprocess,time,statistics,hashlib
prior=ModuleType("testence.evidence.before448")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","64eb0b4:src/testence/evidence/reader.py"]),"prior.py","exec"),prior.__dict__)
def baseline(events):
    issues,_=prior._event_issues(events)
    assert not issues
    prior.order_run_events(events)
def candidate(events):
    issues,ids=reader._event_issues(events,check_order=single)
    assert not issues
    if not ids.in_order:
        reader.order_run_events(events)
import os
reverse=os.environ["TESTENCE_ORDER_REVERSE"]=="yes"
for ds in groups[::-1] if reverse else groups:
    if reverse:ds=ds[::-1]
    total=0
    samples=[]
    for path in ds:
        single=len(ledger_paths(path))==1
        rows=reader._read_ledgers(path,serial=False)
        expected=rows.copy()
        baseline(expected)
        total+=len(rows)
        for i in range(6):
            times=[0.,0.]
            for j in ((0,1,1,0) if (i+ds.index(path))%2==int(reverse) else (1,0,0,1)):
                events=rows.copy()
                fn=(baseline,candidate)[j]
                t=time.perf_counter_ns()
                fn(events)
                times[j]+=(time.perf_counter_ns()-t)/1e6
                assert len(events)==len(expected) and all(a is b for a,b in zip(events,expected))
                del events
            samples.append(times)
        print(path.name,sum(a is not b for a,b in zip(expected,rows)),[list(map(round,times)) for times in samples[-6:]],flush=True)
    a,b=map(sum,zip(*samples))
    print(total,list(map(lambda x:round(x,3),(a,b,100-100*b/a))),sum(y<x for x,y in samples),len(samples),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
}
foreach($reverse in @('yes','no')){
$env:TESTENCE_ORDER_REVERSE=$reverse
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.writer import ledger_paths
from types import ModuleType
import subprocess,time,statistics,hashlib
prior=ModuleType("testence.evidence.before448")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","64eb0b4:src/testence/evidence/reader.py"]),"prior.py","exec"),prior.__dict__)
from testence import metrics
from unittest.mock import patch
print([k for k in vars(metrics) if "ledger" in k or "read" in k])
import os
reverse=os.environ["TESTENCE_ORDER_REVERSE"]=="yes"
for ds in groups[::-1] if reverse else groups:
    if reverse:ds=ds[::-1]
    total=0
    samples=[]
    for path in ds:
        before=prior.read_run_ledgers(path)
        after=reader.read_run_ledgers(path)
        assert before==after and len(before)>0
        total+=len(before)
        del before,after
        expected=None
        times=[0.,0.]
        for j in ((0,1,1,0) if ds.index(path)%2==int(reverse) else (1,0,0,1)):
            with patch.object(metrics,"read_run_ledgers",(prior.read_run_ledgers,reader.read_run_ledgers)[j]):
                t=time.perf_counter_ns()
                report=timing.load(path,include_workload=True)
                times[j]+=(time.perf_counter_ns()-t)/1e6
                output=(json.dumps(report,ensure_ascii=False,allow_nan=False),timing.render(report))
                if expected is not None:assert expected==output
                expected=output
                del report
        samples.append(times)
        print(path.name,list(map(round,times)),flush=True)
    a,b=map(sum,zip(*samples))
    print(total,list(map(lambda x:round(x,3),(a,b,100-100*b/a))),sum(y<x for x,y in samples),len(samples),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
}
$env:TESTENCE_ORDER_REVERSE=$savedDirection
$files=@("src/testence/evidence/reader.py","tests/test_reader_order.py")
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
for f in ["src/testence/evidence/reader.py","tests/test_reader_order.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

On an authorized host run the regression checks serially. Capture logs
in a fresh directory, beginning with the reader controls.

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
$lab="$z/s448-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_reader_order.py tests/test_reader_provenance.py tests/test_reader_snapshot.py tests/test_serial_ledger.py tests/test_comparison_merge.py tests/test_assurance_scope.py tests/test_kernels.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'reader controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
