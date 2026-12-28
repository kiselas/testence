# S8-434 · Which successful steps changed between two runs?

Parent `53f02b5b633564d7eccc5f2d38abdcb52d5f88ac` on
`codex/outcome-scopes`. 27 December 2026. Windows 11, Python 3.13.11.
Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`, Playwright
1.62.0, Chromium Headless Shell, one worker. No live engine, application,
plan or CI changes. No release.

## What the comparison found

On [the original six synthetic runs](repeated-steps.md) the two steps
below both missed the individual top 15 for y and z. Their positions
are clear when comparing changes instead of absolute durations. In
`testence timing runs/s8295-chy-pairedcss runs/s8295-chad-pairedcss --top 2`
they rank first and second. Positive means slower in ad.

| CORE-442, default | Source line | Controller step.end | y self ms | ad self ms | Change ms |
|---|---:|---:|---:|---:|---:|
| s37 exact text | 135 | 293 | 423.0 | 73.2 | −349.8 |
| s34 wrapper around s35 | 109 | 289 | 82.1 | 410.5 | +328.4 |

The two shifts largely cancel. The [step clock](step-clock.md) isolates
the long interval in y inside five sends. In aa, ac and ad the wrapper
spent 409.4, 414.6 and 407.3 ms inside two event waits. The s35 click
inside that wrapper took 35.5–39.9 ms in the engine across all six.
The next text step s38 took 7.4–8.8 ms. A change in one position alone
cannot establish a speedup or the cause of the delay.

A second candidate appeared in all three consecutive pairs. CORE-460
default s10, line 173, controller seq 41 changed by +437.7, +437.5 and
−514.4 ms in y→z, aa→ab and ac→ad. Joined the [driver marks](click-cost.md)
to 618 engine clicks per run by call ID and step order. For this position,
3,698.617 of 3,874.021 ms were before the first attempt (95.47%).
Each click had a single attempt and input. The six corresponding numbers
for CORE-442 s35 were only 2.4–3.3 ms before the first attempt.

| CORE-460 s10 | Host click ms | Driver entry to attempt ms | Check to ready ms | Input to done ms |
|---|---:|---:|---:|---:|
| y | 436.479 | 396.402 | 27.783 | 6.535 |
| z | 872.894 | 844.554 | 19.006 | 4.906 |
| aa | 441.984 | 414.078 | 14.144 | 6.843 |
| ab | 879.588 | 850.126 | 18.891 | 5.664 |
| ac | 878.532 | 859.146 | 10.242 | 5.207 |
| ad | 364.544 | 334.311 | 21.637 | 4.577 |

Next separate prechecks, locator resolution, application readiness and
Playwright polling before this click. Keep one trusted input, normal
actionability, first failures and independent reads. The interval includes
application time. Its size does not predict recoverable time.

## Implementation and evidence

[CLI](../../../../src/testence/cli.py) uses [compare_runs](../../../../src/testence/timing.py)
for two directories. [The offline index](../../../../src/testence/timing_changes.py)
receives paired steps after child subtraction, before profile truncation.
It reuses the ordinary repeat summary. No additional pass through the
ledger. Single-run reports, aggregates and compare on previously loaded
summaries retain the prior interface. See [field rules](../../../en/reference.md).
Masking or variable data can hide differences. Position matching does
not compare every argument, intervening event or underlying claim.

The CLI JSON audit compared y→z, aa→ab, ac→ad and y→ad. All four
comparisons matched 2,432 successful positions per side out of 2,450
completed steps. Independently subtracted direct child times by depth
in the serial ledgers. All 20 returned pairs matched by worker, sequence,
exclusive duration, rank and signed delta. Every previous comparison
field matched the two-summary path. The workload wall percentage stayed
null. Unverified results, failed tests and unknown network mock origin
still require investigation. Preserve 1,063 observations, 1,783 operations,
408 oracles and first violations CORE-455 s131, CORE-463 s45, CORE-458
s82 and CORE-464 s142. Last archive `s8295-chad-pairedcss`.

SwarmLift review 43 identified missing position fields that could conceal
a duplicate. Now withhold on incomplete position keys. Confirmed open
stacks enter the invalid count, profiles and issue lists are generated
by load, and the index stays out of JSON. Added controls for these cases
and changed engine identity or weakened actions. The [test file](../../../../tests/test_timing_changes.py)
contains 41 examples by AST. No pytest or Chromium run on this host
under the background rules. No new assurance or speed result.

## Executed from D:/Projects/testence-s873

Ruff checked 516 project files. Mypy passed on 156 source files and the
test module after annotating its pair helper. The first strict pass had
11 errors on tuple unpacking. Input ledgers are under
`$suite/runs/<run>/run.jsonl`. Read step-clock.json, click-host.json
and click-driver.json under `$z/<run without -pairedcss>/<run>/`.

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
$files=@('src/testence/timing_changes.py','src/testence/timing.py','src/testence/cli.py','tests/test_timing_changes.py')
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/ruff.exe format --check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'format all'}
& .venv/Scripts/ruff.exe check --no-cache src tests bench scripts examples
if($LASTEXITCODE){throw 'lint all'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" src scripts
if($LASTEXITCODE){throw 'mypy'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --check-untyped-defs tests/test_timing_changes.py
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
from testence.cli import main
from contextlib import redirect_stdout
from io import StringIO
import ast, math
tree=ast.parse(Path("tests/test_timing_changes.py").read_text())
print("examples",sum(math.prod(len(d.args[1].elts) for d in n.decorator_list)
          for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")))
def raw(name):
    steps={}
    nested=collections.Counter()
    with (suite/"runs"/name/"run.jsonl").open(encoding="utf-8") as file:
        for record in file:
            e=json.loads(record)
            if e["kind"]!="step.end": continue
            d=e["depth"]
            ms=e["duration_ms"]
            nested[d-1]+=ms
            own=max(0,round(ms-nested.pop(d,0),1))
            k=(e["project_id"],e["case_id"],e["variant_id"],e["step"])
            if e["status"]=="ok":
                assert k not in steps
                steps[k]=e["worker"],e["seq"],own
    assert len(steps)==2432
    return steps
runs=list(map(raw,ARCHIVES))
for i,j in [(0,1),(2,3),(4,5),(0,5)]:
    first,second=[suite/"runs"/ARCHIVES[k] for k in (i,j)]
    output=StringIO()
    with redirect_stdout(output):
        code=main(["timing",str(first),str(second),"--top","5","--json"])
    assert code==0
    data=json.loads(output.getvalue())
    section=data.pop("step_changes")
    assert section["matched"]==section["before_ok"]==section["after_ok"]==2432
    assert data["workload"]["wall_change_pct"] is None
    a,b=runs[i],runs[j]
    assert a.keys()==b.keys()
    delta={k:round(b[k][2]-a[k][2],1) for k in a}
    keys=sorted(delta,key=lambda k:abs(delta[k]),reverse=True)[:5]
    for k,row in zip(keys,section["rows"],strict=True):
        assert tuple(row["before_"+s] for s in ("worker","seq","ms"))==a[k]
        assert tuple(row["after_"+s] for s in ("worker","seq","ms"))==b[k]
        assert row["delta_ms"]==delta[k]
    old=timing.compare(*(timing.load(path,profile_limit=5,include_workload=True) for path in (first,second)))
    assert data==json.loads(json.dumps(old))
    print(i,j,[(a[k][1],delta[k]) for k in keys],"old fields equal")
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
for a,b in [(0,1),(1,2),(0,5)]:
    doc=timing.compare_runs(*(suite/"runs"/ARCHIVES[i] for i in [a,b]),profile_limit=5)
    print(a,b,doc["workload"]["wall_change_pct"],doc["workload"]["differences"])
    print("\n".join(line for line in timing.render(doc).splitlines() if ("Matched ok" in line or "step.end" in line and " -> " in line or "comparison withheld" in line)))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
Get-Date -Format o
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
from poll_context import ARCHIVES
for name in ARCHIVES:
    f=suite/"runs"/name/"run.jsonl"
    clocks={r[0]:r[1:] for r in json.loads((z/name.removesuffix("-pairedcss")/name/"step-clock.json").read_text())}
    print(name)
    with f.open(encoding="utf-8") as file:
        for record in file:
            e=json.loads(record)
            if e["seq"]>296: break
            if e["kind"]=="step.end" and e["seq"] in (41,288,289,293,296):
                n=e["seq"];total,own,ops=clocks[n]
                print(e["case_id"],e["step"],n,round(own/1e6,1),[(k,v[0],round(v[1]/1e6,1)) for k,v in ops.items() if v[1]>=25000000])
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
from click_compare import receipts
from testence.evidence import read_serial_ledger
for name in ARCHIVES:
    folder=z/name.removesuffix("-pairedcss")/name
    events=list(read_serial_ledger(suite/"runs"/name))
    phases,steps=receipts(folder,events)
    assert len(phases)==len(steps)==618
    found=0
    for (cost,marks),e in zip(phases,steps,strict=True):
        if e["seq"] not in (41,288): continue
        found+=1
        print(e["step"],marks["attempt"],marks["input"],marks["retry"],[round(t/1e6,3) for t in (cost.total(),cost["seek"],cost["states"],cost["input"])])
    assert found==2
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proving command on an available test host

Preserve logs under the generated directory. Follow the remaining
[contributor checks](../../../../CONTRIBUTING.md) before integration.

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
$out="$z/s434-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
 $env:PYTHONPATH="$fw/src"
 & $tv -B -m pytest -q tests/test_timing_changes.py tests/test_repeated_steps.py tests/test_profiling.py tests/test_timing_workload.py tests/test_owned_ledger.py tests/test_collection_counts.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
 if($LASTEXITCODE){throw 'timing controls'}
 & $tv -B -m pytest -q --testence-headless --basetemp="$out/regression" --tb=short *> "$out/regression.log"
 if($LASTEXITCODE){throw 'regression'}
} finally { $env:PYTHONPATH=$prev; $lock.Dispose() }
```
