# S8-443 · Faster screen inventory and isolated retry outcomes

27 December 2026 on Windows 11 with Python 3.13.11. Testence
`codex/outcome-scopes` against `f75769f`. NextDish synthetic checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser,
change to CI, application, assertion evaluation or action replay.

## Findings

In each of nd058-463, nd058-470 and nd058-476 one attempt_id
identified 164 tests. In these archives test names were distinct.
NextDish stand/review_queue.py already verifies multiple identity fields
and stand/review_cycle.py requires a single intact scenario. The risk from
[clock review](clock-scope.md) concerned manual selection. No evidence that
the existing NextDish review command accepted those runs as a single case.

[Inventory](../../../../src/testence/inventory.py) previously joined name and
attempt using a delimiter, kept final execution status per test name and
merged traps by name and intent. Independently of these three archives, a
green sibling variant could therefore mark another variant's failure
recovered. A visit now includes test, project, case, variant, worker,
attempt and proof. Matched step starts are consumed once. Within a run
only an explicit retry can transfer a later pass across attempts in the
same worker and case. Traps also distinguish targets. Old unscoped entries
remain separate. Historical recovery flags still merge across runs.

A later navigation cannot locate an earlier failure. A failure pack still
supplies a fallback when no navigation was identified. In each archive
one failure moved to unknown-page. No failure disappeared. Counts by test,
intent and recovery status match. All targets, browser and client API rows,
URLs and legacy text lists match exactly.

In nd058-476, 6,315 targeted starts yielded 1,287 page/target entries.
Parse an element description on first use per page. Bound the network path
cache to 512 entries within this collection only. Ignore unrelated events.
Add successful typed expect_text fingerprint samples with matching returned
dispatch, kept apart from legacy text. The first combined draft displaced
40 legacy examples on nd058-476. The separate list keeps every existing
sample and adds 68 page/text entries per archive. These are authoring hints.
The fingerprint can be partial and is not an assertion oracle.

Of 8,204 starts in nd058-476 only two named a navigation, and no completion
provided page_url. 1,254 of 1,287 entries still have an unknown page.
Avoid guessing pages from API traffic or copying private URLs. Next useful
authoring comparison is a scoped inventory for one case and variant.

## Saved run observations

Each row shows the median of four wall times per revision in ms for
collect only, ordered ABBA BAAB after reading each archive once. Includes
pack lookups. Excludes parsing, reconciliation, Markdown output and test
execution. Times varied with host load.

| Run | Parent | Candidate | Reduction | Failures | Existing texts | Additional samples |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nd058-463 | 112.633 | 83.665 | 25.72% | 102 | 51 | 68 |
| nd058-470 | 120.833 | 84.785 | 29.83% | 94 | 51 | 68 |
| nd058-476 | 139.865 | 90.560 | 35.25% | 94 | 51 | 68 |
| s8295-chad-pairedcss | 39.701 | 27.145 | 31.63% | 18 | 16 | 68 |

The last snapshot retains CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. The larger series retain CORE-341 reload. Source archives
are under `$suite/runs/<run>`. Console measurements only.

## Verification

Ruff checked formatting and lint on 527 files. Mypy passed on src and
scripts (157 files) and the two changed Python files. Python 3.10 syntax
and diff checks passed. [22 controls](../../../../tests/test_inventory_scope.py)
await execution. See [English](../../../en/authoring-generators.md) and
[Russian](../../../ru/authoring-generators.md) author guidance.

Reproduction from the worktree root. The first two measurements were
taken on the parent. Final comparison loads both revisions.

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
from testence.metrics import load_run
from testence import inventory
from collections import Counter,defaultdict
from time import perf_counter
for tag in ["nd058-463","nd058-470","nd058-476",ARCHIVES[-1]]:
    root=suite/"runs"/tag
    events=load_run(root)
    ids=defaultdict(set)
    keys=defaultdict(set)
    for e in events:
        if e["kind"]=="test.start":
            identity=tuple(e.get(k) for k in ("project_id","case_id","variant_id","worker","proof_id"))
            ids[e.get("attempt_id")].add(identity)
            keys[e.get("test"),e.get("attempt_id")].add(identity)
    print(tag,len(events),len(ids),max(map(len,ids.values())),len(keys),max(map(len,keys.values())))
    starts=[e for e in events if e["kind"]=="step.start"]
    ends=[e for e in events if e["kind"]=="step.end"]
    print(len(starts),sum(bool(inventory._navigation_url(e)) for e in starts),sum(bool(e.get("page_url")) for e in ends),Counter(inventory._action(e) for e in starts).most_common(10))
    print("targets",sum(bool(e.get("target")) for e in starts),len(set(e.get("target") for e in starts)))
    t=perf_counter()
    pages=inventory.collect(events,root)
    print(round((perf_counter()-t)*1000,1),len(pages),[sum(len(p[k]) for p in pages.values()) for k in ("targets","api","texts","traps")],len(pages.get("unknown-page",{}).get("targets",{})),flush=True)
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
from testence.metrics import load_run
from testence import inventory
import cProfile,pstats
root=suite/"runs"/"nd058-476"
events=load_run(root)
pr=cProfile.Profile()
pages=pr.runcall(inventory.collect,events,root)
pstats.Stats(pr).strip_dirs().sort_stats("tottime").print_stats(16)
from collections import Counter
print("failed without error",sum(1 for e in events if e["kind"]=="step.end" and e.get("status")=="fail" and not e.get("error")))
print("terminals",Counter((e.get("status"),e.get("rerun"),e.get("assurance")) for e in events if e["kind"]=="test.end"))
print("variants",Counter(bool(e.get("variant_id") and e.get("variant_id")!="default") for e in events if e["kind"]=="test.start"))
print("notes",Counter(k for e in events if e["kind"]=="note" for k in e if k not in events[0]).most_common(27))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/inventory.py","tests/test_inventory_scope.py")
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
for f in ["src/testence/inventory.py","tests/test_inventory_scope.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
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
from testence.metrics import load_run
from testence import inventory
from types import ModuleType
from time import perf_counter_ns
from statistics import median
import subprocess
old=ModuleType("testence.before443")
sys.modules[old.__name__]=old
old.__package__="testence"
exec(compile(subprocess.check_output(["git","show","f75769f:src/testence/inventory.py"]),"prior.py","exec"),old.__dict__)
methods=[old.collect,inventory.collect]
def summary(pages):
    return [sum(len(x[k]) for x in pages.values()) for k in ("targets","api","texts","traps")]+[sum(v["failures"] for x in pages.values() for v in x["traps"].values()),sum(v["then_green"] for x in pages.values() for v in x["traps"].values())]
def rest(pages):
    return {p:{k:v for k,v in x.items() if k not in ("traps","expect_text_samples")} for p,x in pages.items()}
def errors(pages):
    return collections.Counter({})+sum((collections.Counter({(p,v["test"],v["intent"],v["then_green"]):v["failures"]}) for p,x in pages.items() for v in x["traps"].values()),collections.Counter())
for tag in ["nd058-463","nd058-470","nd058-476",ARCHIVES[-1]]:
    root=suite/"runs"/tag
    events=load_run(root)
    a,b=[f(events,root) for f in methods]
    print(tag,summary(a),summary(b),rest(a)==rest(b),errors(a)==errors(b),flush=True)
    left=errors(a)-errors(b)
    right=errors(b)-errors(a)
    print("moved",sum(left.values()),sum(right.values()),sum(v for k,v in right.items() if k[0]=="unknown-page"))
    def flat(pages):
        totals=collections.Counter()
        for x in pages.values():
            for v in x["traps"].values():
                totals[v["test"],v["intent"],v["then_green"]]+=v["failures"]
        return totals
    print("same failures",flat(a)==flat(b))
    print("sample count",sum(len(v["expect_text_samples"]) for v in b.values()),flush=True)
    assert rest(a)==rest(b) and flat(a)==flat(b)
    series=[[],[]]
    for j in [0,1,1,0,1,0,0,1]:
        t=perf_counter_ns()
        pages=methods[j](events,root)
        series[j].append(round((perf_counter_ns()-t)/1e6,3))
        del pages
    x,y=map(median,series)
    print(series,round(x,3),round(y,3),round((1-y/x)*100,2),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

Pending serial verification on an authorized host.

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
$lab="$z/s443-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_inventory_scope.py tests/test_inventory.py tests/test_step_operation.py tests/test_assurance_projection.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'inventory projection'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
