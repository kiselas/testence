# S8-436 · Match the collected contract before publishing a wall-time delta

27 December 2026. Parent `fa1976ff71928f8035187dce97f43972c8bd7b55`
on `codex/outcome-scopes`. Windows 11, CPython 3.13.11. Two synthetic
[1,000-case archives](../collection-guard/envelope-cost.md) with four workers
and six [24-case NextDish archives](step-changes.md) at
`135437be8b459b826ef19cc776fbc177b5686580`, Playwright 1.62.0, Chromium
Headless Shell, one worker. No replay, CI, application or release changes.

## Gap and decision

The [workload comparison](../../../../src/testence/timing_workload.py)
checked ordered node IDs inside each inventory and counted starts for
each node ID. Its declaration digest covered assertion ID, claim, oracle
and required flag. A change to a parameter or an expected value with
the same recorded revisions and unchanged IDs could therefore be invisible
to this check. Actual execution verdicts and reconciliation are separate.

[The new digest](../../../../src/testence/timing_bindings.py) compares the
recorded parameters, claims and complete assertion declarations together
with project, case, variant, plan and policy digests for each node ID.
Sort by node ID before grouping 64 records per JSON array. Sort object keys
recursively and preserve list order, numeric types and missing fields.
Freeze each original collection before reconciliation. Compare all
workers, the starts, the real ends and the two runs. Keep worker completion
order independent. Only an aggregate digest and fixed issue codes reach
the workload summary. An error on either side withholds the wall percentage
even against itself. Old reports lack `bindings` and need rebuilding.

Names alone still work for direct writers. Current pytest starts are
recognized by file, code and node ID or their worker attempt prefix.
Names-only inventories give no evidence about the missing declarations.
Consistently masked fields, expectations computed outside declarations,
omissions in every source and unrecorded actions remain limitations.
This adds no assertion credit. No changes to the timed browser path.

## Archive results

Inspected 8,144 collected rows across 14 inventories against 2,144
starts and ends. All eight projected fields were present. Every legacy
workload field matched the parent. The full comparison kept these results.

| Archive pair | Verified each | Confirmed each | Matching ok steps | bindings prefix |
|---|---:|---:|---:|---|
| r-20261225-202752-a55b62 → r-20261225-202943-b3043e | 996 | 996 | 3,996 | 97bc67f5125a |
| s8295-ch{y,z}, {aa,ab}, {ac,ad} with -pairedcss | 20 | 1,041 | 2,432 | 2968bba52753 |

All four pairs retained `assurance_gap`, `nonpassing_test` and
`unsuccessful_run` on both sides. NextDish also retained
`unknown_network_mock_origin`. No wall percentage in any pair. Last
archive `s8295-chad-pairedcss`. [The four known failures](../collection-guard/ledger-pool.md)
include CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No new defect was injected into these archives.

Alternated three implementations over the same already reconciled rows
and reversed each order. Milliseconds summed across two reads per folder.
Only describe(), including original shard observation, is timed.

| Group | Reads | Parent | Per-node JSON and digest | Batch of 64 | Added ms per read vs parent |
|---|---:|---:|---:|---:|---:|
| Four workers | 4 | 538.674 | 960.301 | 755.631 | 54.24 |
| NextDish | 12 | 628.384 | 820.160 | 821.600 | 16.10 |

Batching saved 21.3% over the per-node comparison on the larger inventories.
NextDish, with 1,063 declarations per run, showed no such advantage.
Both groups pay for stronger checks compared to the parent. No suite
speedup inferred. CPU load was uncontrolled. The next performance question
is whether repeated declaration serialization can be reduced while preserving
exact JSON types and snapshot isolation.

Ruff checked 518 files and mypy checked 157. An earlier archive pass
caught a name collision with the local step variable `opening`. Renamed
the lists and repeated the archive comparison. Review delegation was rate
limited (HTTP 429). No independent review result for this change.

## Reproduce the final archive pass from D:/Projects/testence-s873

Inputs are existing sanitized run*.jsonl and manifests under the paths below.
No new raw output stored. Commands include the parent implementation and an
isolated per-row timing alternative for these complete inventories only.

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
from testence.kernels import reference
for folder in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")]+[suite/"runs"/tag for tag in ARCHIVES]):
    inventory=[]
    started={}
    ended={}
    for path in sorted(folder.glob('run*.jsonl')):
        for e in reference.parse_ledger(path.read_bytes()):
            if e['kind']=='collection.end': inventory.append(e['cases'])
            if e['kind']=='test.start': started[e['nodeid']]=e
            if e['kind']=='test.end': ended[e['nodeid']]=e
    keys='project_id case_id variant_id parameters claims assertions plan_digest policy_digest'.split()
    if folder.name in ('r-20261225-202752-a55b62',ARCHIVES[-1]):
        print([list(e['assertions'][0]) if e.get('assertions') else None for e in [inventory[0][0], next(iter(started.values())), next(iter(ended.values()))]])
    print(folder.name,len(inventory),len(started),len(ended),[(k,sum(k not in c for c in inventory[0]),sum(c.get(k)!=started[c['nodeid']].get(k) for rows in inventory for c in rows),sum(c.get(k)!=ended[c['nodeid']].get(k) for c in inventory[0])) for k in keys])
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
from testence.metrics import read_raw_run
from testence.evidence.reconcile import reconcile_events
from testence import timing_workload as current
from time import perf_counter_ns
from types import ModuleType
import subprocess
base=ModuleType("testence.before")
base.__package__="testence"
exec(compile(subprocess.check_output(["git","show","fa1976f:src/testence/timing_workload.py"]),"before.py","exec"),base.__dict__)
from testence import timing_bindings
original=timing_bindings.binding_digest
def individual(rows):
    enc=json.JSONEncoder(allow_nan=False,sort_keys=True,separators=(",",":")).encode
    import hashlib
    fields=timing_bindings._FIELDS
    stamps=[]
    for row in rows:
        record={k:row[k] for k in fields if k in row}
        stamps.append((row.get("nodeid"),hashlib.sha256(enc(record).encode("ascii")).hexdigest()))
    return current._digest(stamps)
for folders in ([next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]):
    totals=[0,0,0]
    for i,folder in enumerate(folders):
        raw=read_raw_run(folder)
        logical=reconcile_events(raw)
        reports=[None]*3
        order=[(i+k)%3 for k in range(3)]
        for j in (*order,*reversed(order)):
            current.binding_digest=individual if j==1 else original
            proj=[base,current,current][j]
            t=perf_counter_ns()
            report=proj.describe(raw,logical)
            totals[j]+=perf_counter_ns()-t
            if reports[j] is not None and reports[j]!=report: raise ValueError("unstable")
            reports[j]=report
        before,initial,after=reports
        initial.pop("bindings")
        stamp=after.pop("bindings")
        print(folder.name,len(raw),after["verified"],after["confirmed"],stamp[:12],after["issues"])
        if before!=after or initial!=after: raise ValueError([k for k in before if before[k]!=after[k]])
    print('ms before/individual/after',[round(n/1e6,3) for n in totals])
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
from testence import timing_workload as w
import ast,math
tree=ast.parse(Path("tests/test_timing_bindings.py").read_text())
print("defined",sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
for pair in [[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],
             *[ [suite/"runs"/a,suite/"runs"/b] for a,b in zip(ARCHIVES[::2],ARCHIVES[1::2],strict=True)]]:
    doc=timing.compare_runs(*pair,profile_limit=5)
    work=doc["workload"]
    print(pair[0].name,pair[1].name,work["before"]["verified"],work["after"]["verified"],work["before"]["bindings"][:12],work["after"]["bindings"][:12],work["differences"],work["wall_change_pct"],doc["step_changes"].get("withheld"),doc["step_changes"]["matched"])
    print(work["before"]["issues"],work["after"]["issues"])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_bindings.py","src/testence/timing_workload.py","tests/test_timing_bindings.py")
& .venv/Scripts/ruff.exe format --no-cache @files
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

## Pending interactive verification

[46 regression cases](../../../../tests/test_timing_bindings.py) counted by AST.
No new pytest or browser run under the main laptop background rules.
Run sequentially when interactive execution is available. Inspect the first
failure before continuing. Logs and fresh temp roots are under `$lab`.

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
$lab="$z/s436-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_bindings.py tests/test_collection_counts.py tests/test_owned_ledger.py tests/test_timing_workload.py tests/test_timing_changes.py tests/test_timing_network.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'binding comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
