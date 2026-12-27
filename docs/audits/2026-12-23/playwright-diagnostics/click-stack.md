# S8-453 · Cost of the second Python stack in Playwright

Parent `590c8872ffd94ae3de6924790345517a6edce87f` on
`codex/outcome-scopes`. 27 December 2026. Windows 11, CPython 3.13.11,
Playwright Python 1.62.0, NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Lab only. No package,
engine, plan, NextDish, CI or release changes.

## Measured intervals

Used [six serial captures](step-changes.md) named
`s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`. Matched 2,450 step ends per run
to step-clock sequence numbers. Each run has 618 successful leaf clicks
matched to host and driver events plus 43 other Frame clicks outside
this sample. All 3,708 had a single input. Six also recorded cover and
retry markers. Preserve Playwright actionability including those checks.

| Target | Clicks | Host click ms | Before first attempt ms | Readiness ms | Outside driver ms |
|---|---:|---:|---:|---:|---:|
| Direct role | 3,012 | 99,599.79 | 11,846.26 | 61,211.02 | 3,237.46 |
| [Initial menu](click-seek.md) | 144 | 41,108.12 | 36,038.13 | 3,324.79 | 180.85 |
| Scoped role | 414 | 19,126.39 | 5,445.17 | 9,908.80 | 473.86 |
| Other CSS | 132 | 4,612.78 | 1,272.01 | 2,321.65 | 139.03 |
| Label | 6 | 213.54 | 16.44 | 160.63 | 6.94 |
| All | 3,708 | 164,660.62 | 54,618.01 | 76,926.89 | 4,038.14 |

Rounded step.end duration sums to 180,111.1 ms. Secondary calls in the
step clock total 14,266.16 ms. The clocks have different boundaries.
The residual outside the driver includes scheduling, Python and IPC.
These archives have no individual stack timings. First menu search
remains higher priority. Changing readiness checks would risk false
passes.

## Source and model

In the installed binding, `_sync_base.py:108–109` fills both
`__pw_stack__` for API metadata and `__pw_stack_trace__` for error
reporting. The latter calls `traceback.extract_stack(limit=10)` even
on success. CPython 3.13 checks the line cache for each distinct file
during extraction even with deferred line lookup. In
`_connection.py:403–409,498` the callback takes the task summary
and formats it on a protocol error. [Experiment](../../../../bench/click_stack.py)
keeps the first stack intact. It only stores filenames, line numbers
and function names for the second. It formats those on demand.

The offline model used six coordinates per click, including the 85
distinct test lines recorded in the archive and five frames from
current code. The final function label is a placeholder. No historical
stack was available. All 3,708 rendered lists matched exactly against
stdlib for the model. The same pinned files stayed in place. Times
are ms per 618 records, averaging the two observations within each
alternating ABBA or BAAB group.

| Archive suffix | Native | Deferred | Native with formatting | Deferred with formatting |
|---|---:|---:|---:|---:|
| y | 109.918 | 1.809 | 151.864 | 138.678 |
| z | 101.285 | 1.418 | 131.060 | 129.022 |
| aa | 107.775 | 1.176 | 150.024 | 135.572 |
| ab | 117.418 | 2.526 | 141.435 | 148.699 |
| ac | 116.767 | 1.390 | 140.915 | 143.574 |
| ad | 119.042 | 2.241 | 134.362 | 150.468 |
| Median | 113.343 | 1.614 | 141.175 | 141.126 |

This isolates summary construction from already enumerated frame
records. It omits stack walking, thread checks, proxy dispatch, the
real action and browser latency. Rendering every time splits 3–3.
Do not extrapolate this result to a suite or deploy the hook.

## Completed checks

Read-only archive analysis and format comparison, Ruff across 542
files, mypy on 158 source files and both changes, Python 3.10 syntax
and diff checks passed. Initial digest check caught a transcribed
63-character pin for `_connection.py`. Corrected against local SHA-256
before measurement. Used explicit package bases for the namespace
package and rejected modules without source paths. The 14 controls
in [test_click_stack.py](../../../../tests/test_click_stack.py) are
an AST count. No pytest or Chromium run in this slice. No fresh run
ID. Last archive `s8295-chad-pairedcss` has outstanding failures
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No assertion or claim changed.

Run from the worktree root at this revision. Inputs are in the
ignored NextDish runs and Testence output folders named in the command.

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
from click_compare import receipts
from dashboard_report import targets
from collections import Counter,defaultdict
from statistics import median
from math import ceil
data=defaultdict(Counter)
marks=Counter()
positions=[]
clicks=[]
for name in ARCHIVES:
    events=read_serial_ledger(suite/"runs"/name)
    entry=targets(events,name)
    folder=z/name.removesuffix("-pairedcss")/name
    phases,steps=receipts(folder,events)
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    clock=json.loads((folder/"step-clock.json").read_bytes())
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    clocks={r[0]:r[-1] for r in clock}
    for (c,m),e in zip(phases,steps,strict=True):
        assert e["status"]=="ok" and not e["children"]
        start=starts[e["proof_id"],e["step"]]
        group="entry" if e["seq"] in entry else start["target"].split("=")[0]
        if "within=(" in start["target"]:group+="-child"
        positions.append(start["source_line"])
        row=clocks[e["seq"]]
        assert row["click"][0]==1
        marks.update(m)
        counts=Counter(c)
        counts.update(n=1,total=c.total(),step=round(e["duration_ms"]*1e6),fp=sum(v[1] for k,v in row.items() if k!="click"))
        data[group].update(counts)
        clicks.append((group,c,m,e,row))
print(marks)
for k,v in data.items():print(k,{key:round(value/1e6,2) if key!="n" else value for key,value in v.items()})
for k in ["seek","states","input","point","host"]:
    a=sorted(c[k]/1e6 for g,c,*_ in clicks if g!="entry")
    print(k,[round(t,1) for t in (sum(a),median(a),a[ceil(.95*len(a))-1],max(a))])
print("state bins",sorted(Counter(min(12,int(c["states"]/5000000)) for g,c,*_ in clicks).items()))
print("total",sum(data.values(),Counter()))
import time,traceback,linecache
from types import SimpleNamespace
sys.path.insert(0,str(Path("bench").resolve()))
import click_stack as lab
from testence.dsl import steps as dsl
lab.check_binding()
def site(path,name):
    code=SimpleNamespace(co_filename=str(Path(path).resolve()),co_name=name)
    return SimpleNamespace(f_code=code,f_globals={})
fixed=((site(lab._sync_base.__file__,"_sync"),109),
       (site(lab._generated.__file__,"click"),17876),
       (site(lab.playwright_cdp.__file__,"click"),1477),
       (site(dsl.__file__,"invoke"),168),
       (site(dsl.__file__,"click"),639))
last=site(suite/"test_banquet_template.py","archived")
frames=[(*fixed,(last,number)) for number in positions]
allowed={f.f_code.co_filename for f,n in frames[0]}
def original(row):
    summary=traceback.StackSummary.extract(iter(row),limit=10)
    summary.reverse()
    return summary
def delayed(row):
    return lab.capture(iter(row),allowed)
print("rows",len(frames),len(set(positions)),min(positions),max(positions))
assert len(frames)==3708
for row in frames:
    assert all(linecache.getline(f.f_code.co_filename,n).strip() for f,n in row)
    assert original(row).format()==delayed(row).format()
print("same rendered text",len(frames))
for render in (False,True):
    pairs=[]
    for i in range(6):
        chunk=frames[i*618:(i+1)*618]
        arms=(original,delayed)[::1 if i%2==0 else -1]
        times=Counter()
        for fn in (*arms,*reversed(arms)):
            begin=time.perf_counter_ns()
            for row in chunk:
                sample=fn(row)
                if render: sample.format()
            times[fn.__name__]+=time.perf_counter_ns()-begin
        pairs.append(tuple(round(times[k]/2e6,3) for k in ("original","delayed")))
    print("render",render,pairs,"median",median(x for x,y in pairs),median(y for x,y in pairs))

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("bench/click_stack.py","tests/test_click_stack.py")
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --explicit-package-bases --follow-imports=silent --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["bench/click_stack.py","tests/test_click_stack.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Pending interactive verification

Only use the dedicated synthetic process with fixed files. The check
pins the binding version and two implementation hashes. The temporary
module reference is scoped and restored. Unknown frames, explicit
frames, other limits and foreign threads use stdlib. Digest checks
before and after each block cannot detect a change reverted inside
the block. Arbitrary project code, loaders and moving source files
are out of scope. An upstream supported interface or separate
isolation design would be needed for general use.

Compare native, audited and deferred error types and complete stacks
for duplicate, disabled, hidden, covered and missing buttons. Require
zero input on each. Check the visible counter, diagnostic fingerprint,
ledger and 289 trusted inputs including warmup. Reject any fallback,
diagnostic mismatch or unexpected event. Inspect host CPU, paired
wall differences across 12 groups and p95. Repeat in a fresh process
before drawing conclusions. Store raw data only under the ignored
output path. Run serially on a permitted device.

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
$lab="$z/s453-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_click_stack.py tests/test_dsl_readers.py tests/test_failure_diagnostics.py tests/test_playwright_wait.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'stack controls'}
    & $tv -B bench/click_stack.py > "$lab/click-stack.jsonl" 2> "$lab/click-stack.err"
    if($LASTEXITCODE){throw 'stack comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
