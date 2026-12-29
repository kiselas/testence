# S8-451 · Clock keys when merging pytest workers

27 December 2026 on Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `0ec50ba`. Synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser execution,
product changes, CI job or release.

## Decision

The [reader](../../../../src/testence/evidence/reader.py) can use
`itemgetter("ts", "seq")` for a stable chronological merge only after
the full integrity scan saw built-in string timestamps and integer
sequences on every input record. A single missing or noncanonical field,
or any damage, uses the existing converting key for the entire merge.
Keep timestamp and sequence as separate fields. Shard-local sequences
can tie. The physical reader and [ordered serial path](reader-order.md)
retain their semantics.

[15 additional controls](../../../../tests/test_reader_merge.py)
cover worker ties, missing or non-string timestamps in the last shard,
numeric comparison of legacy strings, a torn tail, duplicate event and
missing manifest. They have not been run.

## Source of cost

Initial samples with the parent reader in milliseconds. SHA-256 covers
the original bytes including any torn tail. The table omits adaptation,
filesystem checks and manifest validation from the individual columns.
The total includes them.

| Archived run | Bytes | Read bytes | SHA-256 | Parser | Event checks | Sort | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| r-20261225-202752-a55b62 | 35609320 | 18.4 | 31.5 | 731.5 | 35.7 | 152.0 | 1029.7 |
| r-20261225-202943-b3043e | 35601034 | 21.2 | 32.2 | 791.6 | 28.9 | 29.3 | 964.2 |
| s8295-chad-pairedcss | 10121526 | 5.0 | 8.7 | 201.1 | 9.8 | 0 | 239.1 |

A discarded reference kernel prototype kept field names and values in
separate bounded dictionaries and omitted event IDs from value pooling.
Its first two files suggested about 9% lower decoding time. Across all
16 files and 96,988 records, normalized JSON including key order matched
independent per-line json.loads. Four-worker decoding took 0.73% longer
forward and 4.55% less time in reverse. NextDish took 0.13% and 1.73%
longer. The decoder remains unchanged.

## Measurements and limitations

ABBA or BAAB pairs per archive with reversed order in a fresh process.
The first two lines per group cover validation and sorting of decoded
events only. Six paired blocks per archive, with object identity and
order verified against the parent. Whole reads cover disk through
read_run_ledgers, two calls per arm per archive. Timings are sums in ms.

| Scope | Group | Order | Parent | Candidate | Faster blocks |
| --- | --- | --- | ---: | ---: | ---: |
| Validation and sorting | 4 workers | Forward | 1376.512 | 1340.641 | 6/12 |
| Validation and sorting | 4 workers | Reverse | 1525.755 | 1438.404 | 5/12 |
| Validation and sorting | NextDish | Forward | 706.206 | 752.483 | 19/36 |
| Validation and sorting | NextDish | Reverse | 881.953 | 879.095 | 17/36 |
| Whole read | 4 workers | Forward | 4054.132 | 3815.090 | 2/2 |
| Whole read | 4 workers | Reverse | 3697.857 | 3261.852 | 2/2 |
| Whole read | NextDish | Forward | 2972.472 | 3023.736 | 4/6 |
| Whole read | NextDish | Reverse | 2582.368 | 2774.308 | 1/6 |

The validation and ordering totals fell 2.61% and 5.73% on four
workers. Only 11 of 24 blocks were faster. The whole reader saved
5.90% and 11.79% in these samples. Single-ledger NextDish never enters
the new merge and took 1.72% and 7.43% longer. Keep this regression
signal open. In two further instrumented passes the unchanged
`_read_shard` stage accounted for +76.7 and +80.9 ms on NextDish, while
event checks changed by −7.5 and +10.6 ms. On four workers the two
instrumented totals went from 3383.5 to 3269.9 and 3304.1 to 3378.7 ms.
Garbage collection alone varied by up to 104 ms between arms. No stable
whole-reader or browser speedup claim. Recheck on an idle host before
promoting this candidate.

Compared all rows from the eight primary archives and 77 additional
archives. Freeze only the reader's generated damage timestamp for
comparison. The 63 old retries retain their raw rows. Their shared pack
is detected later during [reconciliation](terminal-profile.md). Seven of
14 other inputs retained reader damage including torn tails, duplicate
event IDs, missing manifests, digest and shard errors. No difference in
event order or diagnostics. Open NextDish failures from the last archive
remain CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Reproduction

Ruff checked formatting and lint on 538 files. Mypy passed on 158 source
and script files and both changed files. Python 3.10 syntax, AST count
and diff checks passed. Run from the checkout root with ignored local
archives. Separate processes for comparison and instrumentation.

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
try {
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
import os
reverse=os.environ["TESTENCE_ORDER_REVERSE"]=="yes"
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.writer import ledger_paths
from types import ModuleType
import subprocess,time,statistics,hashlib
prior=ModuleType("testence.evidence.before451")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","0ec50ba:src/testence/evidence/reader.py"]),"prior.py","exec"),prior.__dict__)
def baseline(events):
    issues,ids=prior._event_issues(events,check_order=single)
    assert not issues
    if not ids.in_order:prior.order_run_events(events)
def candidate(events):
    issues,ids=reader._event_issues(events,check_order=single,check_merge=not single)
    assert not issues
    if ids.typed_merge:events.sort(key=reader.itemgetter('ts','seq'))
    elif not ids.in_order:reader.order_run_events(events)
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

    a,b=map(sum,zip(*samples))
    print(total,list(map(lambda x:round(x,3),(a,b,100-100*b/a))),sum(y<x for x,y in samples),len(samples),flush=True)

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
import os
reverse=os.environ["TESTENCE_ORDER_REVERSE"]=="yes"
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.writer import ledger_paths
from types import ModuleType
import subprocess,time,statistics,hashlib
prior=ModuleType("testence.evidence.before451")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","0ec50ba:src/testence/evidence/reader.py"]),"prior.py","exec"),prior.__dict__)
from datetime import datetime,timezone
class Frozen(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,27,17,0,tzinfo=timezone.utc)
reader.datetime=prior.datetime=Frozen
for ds in groups[::-1] if reverse else groups:
    total=[0.,0.]
    win=count=0
    for i,root in enumerate(ds[::-1] if reverse else ds):
        times=[0.,0.]
        expected=None
        for j in ((0,1,1,0) if (i+int(reverse))%2==0 else (1,0,0,1)):
            read=(prior,reader)[j].read_run_ledgers
            start=time.perf_counter_ns()
            events=read(root)
            times[j]+=(time.perf_counter_ns()-start)/1e6
            if expected is not None:assert events==expected
            else:expected=events
            del events
        count+=len(expected)
        del expected
        total=[a+b for a,b in zip(total,times)]
        win+=times[1]<times[0]
    print(count,[round(t,3) for t in total],round(100-100*total[1]/total[0],2),win,len(ds),flush=True)
counts=collections.Counter()
for file in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in file.parts):continue
    if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
    path=file.parent
    events=reader.read_run_ledgers(path)
    assert events==prior.read_run_ledgers(path)
    counts[tuple(e["integrity_code"] for e in events if e["kind"]=="ledger.damage")]+=1
print(sum(counts.values()),counts)
counts.clear()
folders=z/"pytest-full365"
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
        events=reader.read_run_ledgers(path)
        assert events==prior.read_run_ledgers(path)
        counts[tuple(e["integrity_code"] for e in events if e["kind"]=="ledger.damage")]+=1
print(sum(counts.values()),counts)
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
import os
reverse=os.environ["TESTENCE_ORDER_REVERSE"]=="yes"
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.evidence import reader
from testence.evidence.writer import ledger_paths
from types import ModuleType
import subprocess,time,statistics,hashlib
prior=ModuleType("testence.evidence.before451")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","0ec50ba:src/testence/evidence/reader.py"]),"prior.py","exec"),prior.__dict__)
from datetime import datetime,timezone
class Frozen(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,27,17,0,tzinfo=timezone.utc)
reader.datetime=prior.datetime=Frozen
import gc
def account(mod,name):
    f=getattr(mod,name)
    def measured(*a,**kw):
        start=time.perf_counter_ns()
        value=f(*a,**kw)
        t[name]+=(time.perf_counter_ns()-start)/1e6
        return value
    setattr(mod,name,measured)
for arm in (prior,reader):
    for name in ("_read_shard","_event_issues"):
        account(arm,name)
def collect(phase,info):
    global gc_start
    if phase=="start":gc_start=time.perf_counter_ns()
    elif phase=="stop":t["gc"]+=(time.perf_counter_ns()-gc_start)/1e6
t=collections.Counter()
gc.callbacks.append(collect)
for ds in groups[::-1] if reverse else groups:
    total=[collections.Counter(),collections.Counter()]
    for i,root in enumerate(ds[::-1] if reverse else ds):
        for j in ((0,1,1,0) if (i+int(reverse))%2==0 else (1,0,0,1)):
            read=(prior,reader)[j].read_run_ledgers
            t=collections.Counter()
            start=time.perf_counter_ns()
            events=read(root)
            t["total"]=(time.perf_counter_ns()-start)/1e6
            t["remainder"]=t["total"]-t["_read_shard"]-t["_event_issues"]
            total[j].update(t)
            del events
    print([{k:round(v,1) for k,v in x.items()} for x in total],flush=True)
gc.callbacks.remove(collect)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
}
} finally {
    $env:TESTENCE_ORDER_REVERSE=$savedDirection
}
$files=@("src/testence/evidence/reader.py","tests/test_reader_merge.py")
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
for f in ["src/testence/evidence/reader.py","tests/test_reader_merge.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof

Use a permitted interactive host for the sequential suite. No background
pytest on the coordinator. Keep new logs and basetemp directories separate.
Prioritize the outstanding live Playwright comparisons over more speculative
dictionary changes. Compare unchanged UI claims and independent reads,
including negative cases and the per-test timing distribution.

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
$lab="$z/s451-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_reader_merge.py tests/test_reader_order.py tests/test_terminal_profile.py tests/test_reader_provenance.py tests/test_reader_snapshot.py tests/test_serial_ledger.py tests/test_comparison_merge.py tests/test_assurance_scope.py tests/test_kernels.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'reader controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
