# S8-441 · Cost of assurance on saved runs

27 December 2026. Windows 11, Python 3.13.11. Testence
`codex/outcome-scopes` against `0fdd39b`, synthetic NextDish checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No new run or change to
browser actions, runner, test plans, execution status or CI.

## Finding

[Attempt evaluation](../../../../src/testence/assurance.py) previously
scanned every observation several times, building an intermediate list of
valid events. Checking membership in sorted lists of rejected IDs also
made large numbers of mismatches expensive. Collect UI, persistence and
required IDs in one traversal of the declarations. Classify each observed
ID once and sort only for diagnostic output. Check every occurrence for
binding conflicts until the first mismatch. A duplicate cannot earn credit
or override the existing integrity error. Optional UI proof still requires
a matching UI step. A required read with a persistence error earns no credit.

Compared the complete reconciled event lists for each archive and the
individual verdict dictionaries for all **2,144** attempts. No differences.
The [same archives as S8-440](profile-ranking.md) yielded 1,992 verified
and 8 violated attempts on the two scale runs and 120 verified and 24
violated on six NextDish runs. Respective sums of credited required
assertions were 1,992 and 6,246. Last archive `s8295-chad-pairedcss`
retains CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No product fix or reclassification.

One serial pass over all already decoded attempts in each block. Block order
ABBA BAAB, A parent and B candidate. Elapsed milliseconds per block.

| Group | A | B | Median A → B | Reduction |
| --- | --- | --- | --- | --- |
| 2 × 1,000, four workers | 156.717 / 142.714 / 141.242 / 119.091 | 127.807 / 122.265 / 115.471 / 147.403 | 141.978 → 125.036 | 11.93% |
| 6 × 24 NextDish | 160.513 / 171.649 / 180.047 / 204.123 | 157.424 / 154.826 / 164.320 / 222.137 | 175.848 → 160.872 | 8.52% |

About 8.5 ms per 1,000 scale cases for this operation. Ranges overlap.
The comparison excludes parsing and browser execution. No extrapolation to
the six-hour suite or estimate for the complete report.

## Where the rest of the report time went

Instrumented one earlier serial load per archive on the parent. Subtracted
nested timers to avoid double counting. Values are sums in ms per group.

| Group | Total | Decode | Other report work | Reconcile | Merge and manifest | Other shard work | Event IDs | Disk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Scale | 2555.54 | 1207.19 | 676.54 | 306.42 | 144.95 | 138.88 | 56.32 | 25.25 |
| NextDish | 1497.59 | 818.24 | 323.85 | 167.86 | 46.55 | 92.78 | 29.42 | 18.89 |

The first scale and last NextDish samples had only 23 and 33 record
layouts respectively. Every event ID was unique. Compared four isolated
decoder alternatives in memory. Confirmed each reserialized ledger against
the original SHA-256. One pass in alternating order by folder.

| Group | [Parent](../collection-guard/ledger-pool.md) | Prepopulate keys and update | Exclude event ID from pool | Assign by shared keys |
| --- | ---: | ---: | ---: | ---: |
| Scale, ms | 958.440 | 1036.307 | 1003.955 | 1003.249 |
| NextDish, ms | 837.399 | 836.764 | 855.346 | 879.843 |

Separately, avoiding decoding the repeated trailing test name took
1116.103 vs 1100.445 ms on scale and 849.168 vs 881.709 ms on NextDish.
None of these decoder changes were adopted.

## Checks and reproduction

Ruff format and lint on 525 files, mypy on 157 source files and the two
changed Python files, Python 3.10 grammar and diff checks passed.
[Eleven controls](../../../../tests/test_assurance_projection.py)
cover optional verdicts, mixed duplicate bindings, missing UI steps and
1,000 mismatches beside one valid read. Pending pytest on an authorized
host. Keep the existing corpus and compare assurance and execution separately.

From the worktree root. The phase and decoder studies preceded the edits.
Use the parent for the first four commands to reproduce that attribution,
then the candidate for the verdict comparison and static checks. Console
only. Archives under `$z/scale306/0-{full,shell}/runs` and
`$suite/runs` as listed in [poll_context.py](poll_context.py).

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
from testence.evidence import reader,reconcile
from testence import kernels,metrics
from time import perf_counter_ns
from unittest.mock import patch
from contextlib import ExitStack
from collections import Counter
import time
def capture(obj,method,label):
    fn=getattr(obj,method)
    def measured(*a,**kw):
        start=perf_counter_ns()
        try: return fn(*a,**kw)
        finally: phases[label]+=perf_counter_ns()-start
    return patch.object(obj,method,measured)
with ExitStack() as stack:
    for m in ((Path,"read_bytes","disk"),(kernels,"parse_ledger","decode"),
              (reader,"_read_shard","shard"),(reader,"_event_issues","ids"),
              (metrics,"read_raw_run","raw"),(reconcile,"_reconcile","reconcile")):
        stack.enter_context(capture(*m))
    for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
        sums=Counter()
        for folder in folders:
            phases=Counter()
            start=perf_counter_ns()
            report=timing.load(folder)
            total=perf_counter_ns()-start
            phases["rest"]=total-phases["raw"]-phases["reconcile"]
            phases["merge_manifest"]=phases["raw"]-phases["shard"]-phases["ids"]
            phases["envelope_hash"]=phases["shard"]-phases["disk"]-phases["decode"]
            phases.pop("raw")
            phases.pop("shard")
            assert sum(phases.values())==total
            sums.update(phases)
            print(folder.name,report["tests"],report["profile"]["steps"],round(total/1e6,2))
        print({k:round(v/1e6,2) for k,v in sums.most_common()},round(sum(sums.values())/1e6,2),flush=True)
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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
for folder in [groups[0][0],groups[1][-1]]:
    sizes=collections.Counter()
    keys=collections.Counter()
    kind=collections.Counter()
    pools=collections.defaultdict(set)
    counts=collections.Counter()
    for path in ledger_paths(folder):
        prefix=None
        for line in path.read_bytes().split(b"\n"):
            if not line: continue
            reuse=prefix and line.startswith(prefix[0])
            event=json.loads(b'{"'+line[len(prefix[0]):] if reuse else line)
            if event["kind"]=="test.start": prefix=reference._binding_prefix(event) if len(line)<=65536 else None
            if event["kind"]=="test.end":prefix=None
            key=(bool(reuse),event["kind"])
            keys[bool(reuse),tuple(event)]+=1
            kind[key]+=1
            sizes[key]+=len(line)
            for k,v in event.items():
                if isinstance(v,str) and len(v)<=256:
                    counts[k]+=1
                    pools[k].add(v)
    print(folder.name,len(keys),kind.most_common(16))
    for (reuse,shape),cnt in keys.most_common(10): print(cnt,int(reuse),','.join(shape))
    print("strings",[(k,n,len(pools[k])) for k,n in counts.most_common(15)])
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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
import subprocess,time,hashlib,statistics
from types import ModuleType
src=subprocess.check_output(["git","show","0fdd39b:src/testence/kernels/reference.py"]).decode()
def parser(source):
    m=ModuleType("testence.kernels.candidate")
    m.__package__="testence.kernels"
    exec(compile(source,"candidate.py","exec"),m.__dict__)
    return m.parse_ledger
def check(rows):
    return hashlib.sha256(b"".join((json.dumps(e,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode() for e in rows)).digest()
def size(rows):
    return sum(map(sys.getsizeof,rows))+sum({id(v):sys.getsizeof(v) for e in rows for v in (*e.keys(),*e.values()) if type(v) is str}.values())
# Keep a dictionary of keys in the same insertion order, with no row values.
i=src.index("            for k, v in event.items()")
j=src.index("            claims = event.get",i)
s=src[:i]+'''            layout = tuple(event)
            names = shapes.get(layout)
            if names is None:
                names = dict.fromkeys(layout)
                if len(shapes)<64 and len(layout)<=32 and all(len(k)<=128 for k in layout):
                    shapes[layout] = names
            complete.update(names)
            complete.update(event)
            for k in names:
                v = event[k]
                if type(v) is str and len(v)<=256:
                    complete[k] = share(v,v)
'''+src[j:]
s=s.replace("    pool:","    shapes = {}\n    pool:")
# Avoid retaining distinct event IDs in the value pool.
a=src.replace("if isinstance(v, str) and len(v) <= 256","if type(v) is str and k != 'event_id' and len(v) <= 256")
# Preserve a single immutable key for repeated record shapes. Use ordinary
# assignment rather than another per-field pass through the value pool.
b=s.replace("            complete.update(event)\n","").replace("                if type(v) is str and len(v)<=256:\n                    complete[k] = share(v,v)","                complete[k] = share(v,v) if type(v) is str and len(v)<=256 else v")
methods=[parser(x) for x in (src,s,a,b)]
for folders in groups:
    total=[0]*len(methods)
    mem=[0]*len(methods)
    for i,folder in enumerate(folders):
        for path in ledger_paths(folder):
            raw=path.read_bytes()
            digest=hashlib.sha256(raw).digest()
            for j in (range(4) if not i%2 else reversed(range(4))):
                t=time.perf_counter_ns()
                rows=methods[j](raw)
                total[j]+=time.perf_counter_ns()-t
                assert check(rows)==digest
                mem[j]+=size(rows)
                del rows
    print([round(x/1e6,3) for x in total],mem,flush=True)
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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
import subprocess,time,hashlib,statistics
from types import ModuleType
src=subprocess.check_output(["git","show","0fdd39b:src/testence/kernels/reference.py"]).decode()
def parser(source):
    m=ModuleType("testence.kernels.candidate")
    m.__package__="testence.kernels"
    exec(compile(source,"candidate.py","exec"),m.__dict__)
    return m.parse_ledger
def check(rows):
    return hashlib.sha256(b"".join((json.dumps(e,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode() for e in rows)).digest()
def size(rows):
    return sum(map(sys.getsizeof,rows))+sum({id(v):sys.getsizeof(v) for e in rows for v in (*e.keys(),*e.values()) if type(v) is str}.values())
# End with the exact canonical test field from test.start. Replace a complete
# trailing member only when the header has already been matched.
s=src.replace("    raw_decode =", "    tail = None\n    raw_decode =").replace(
    """            record = b'{"' + data[start + len(reuse[0]) : stop]""","""            first = start + len(reuse[0])
            omit = tail and data.endswith(tail, first, stop)
            if omit:
                record = b'{"' + data[first:stop-len(tail)] + b"}"
            else:
                record = b'{"' + data[first:stop]""").replace("        if isinstance(event, dict):\n            if event.get", """        if reuse and omit:
            event["test"] = label
        if isinstance(event, dict):
            if event.get""").replace("            elif event.get(\"kind\")", """                label = event.get("test")
                tail = (b',"test":'+json.dumps(label,ensure_ascii=False).encode("utf-8","surrogatepass")+b"}") if binding and isinstance(label,str) else None
            elif event.get("kind")""")
methods=[parser(x) for x in (src,s)]
for folders in groups:
    total=[0,0]
    reduced=0
    hits=0
    for i,folder in enumerate(folders):
        for path in ledger_paths(folder):
            raw=path.read_bytes()
            digest=hashlib.sha256(raw).digest()
            for j in (range(2) if not i%2 else reversed(range(2))):
                t=time.perf_counter_ns()
                rows=methods[j](raw)
                total[j]+=time.perf_counter_ns()-t
                assert check(rows)==digest
                if j==1:
                    tail=None
                    for line,e in zip(raw.split(b"\n"),rows):
                        if e["kind"]=="test.start":
                            tail=b',"test":'+json.dumps(e.get("test"),ensure_ascii=False).encode()+b"}"
                        elif e["kind"]=="test.end":tail=None
                        elif tail and line.endswith(tail):
                            hits+=1
                            reduced+=len(tail)-1
                del rows
    print([round(x/1e6,3) for x in total],hits,reduced,flush=True)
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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence import assurance, metrics
from testence.evidence import reconcile
from unittest.mock import patch
from types import ModuleType
from time import perf_counter_ns
from statistics import median
import subprocess
old=ModuleType("testence.before441")
old.__package__="testence"
exec(compile(subprocess.check_output(["git","show","0fdd39b:src/testence/assurance.py"]),"prior.py","exec"),old.__dict__)
methods=[old.evaluate_attempt,assurance.evaluate_attempt]
def observe(events,end):
    copy=end.copy()
    cases.append(([copy if e is end else e for e in events],copy))
    return old.evaluate_attempt(events,end)
for folders in groups:
    cases=[]
    for folder in folders:
        raw=metrics.read_raw_run(folder)
        with patch.object(reconcile,"evaluate_attempt",observe):
            prior=reconcile.reconcile_events(raw)
        assert prior==reconcile.reconcile_events(raw)
        del prior,raw
    before=[methods[0](*case) for case in cases]
    assert before==[methods[1](*case) for case in cases]
    print(len(cases),collections.Counter(x["assurance"] for x in before),sum(x["observed_required_assertions"] for x in before))
    series=[[],[]]
    for index in [0,1,1,0,1,0,0,1]:
        fn=methods[index]
        start=perf_counter_ns()
        for pair in cases: fn(*pair)
        series[index].append(round((perf_counter_ns()-start)/1e6,3))
    a,b=map(median,series)
    print(series,round(a,3),round(b,3),round(100*(1-b/a),2),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/assurance.py","tests/test_assurance_projection.py")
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
for f in ["src/testence/assurance.py","tests/test_assurance_projection.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

Next serial proof, not run. Logs under the fresh directory below.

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
$lab="$z/s441-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_assurance_projection.py tests/test_assurance.py tests/test_assurance_scope.py tests/test_assurance_inventory.py tests/test_ui_interrupted_writes.py tests/test_release_corpus.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'attempt verdicts'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
