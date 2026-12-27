# S8-468 · Time spent reading and pausing during a joint UI check

27 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against
`1de5304c48dfd23fae121cdefc7ab2c5c261743f`.
Synthetic NextDish revision `135437be8b459b826ef19cc776fbc177b5686580`.
Chromium Headless Shell, one worker. No new browser run, CI or release.

## What consumed 120 seconds

The [six archived modules](private-fingerprints.md) each recorded two
joint checks for banquets.ru.core-463. Matched all 2,450 step ends in
each ledger to the host clock by sequence. Selected leaves s45 and s92
from the same proof as the two reported mismatches. Each leaf failed
with five distinct failed UI assertions. The driver returned a result
in all twelve calls. None of the twelve groups held simultaneously.

| Interval | Calls | Total ms |
|---|---:|---:|
| observe_together | 12 | 120,049.600 |
| get_attribute | 2,403 | 12,966.121 |
| wait_for_timeout | 2,398 | 106,941.701 |

Host calls to wait_for_timeout accounted for 89.08% of the grouped
check time. This includes scheduling and transport. Mismatches persist
to the deadline. Removing pauses would increase load without establishing
an earlier verdict. The archived clocks report three read errors but do
not identify their class, count changes or establish the last on-time
reply. Keep the deadline and the [remount schedule](../together/remount.md).

Last archive `s8295-chad-pairedcss` with CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142 outstanding. Inputs are
`$suite/runs/s8295-ch{y,z,aa,ab,ac,ad}-pairedcss/run.jsonl` and
`$z/s8295-ch*/**/step-clock.json`. These data do not establish an
improvement in browser time or the cause of the UI defects.

## New evidence

* [Sampling](../../../../src/testence/engine/row.py) uses the existing
  clock boundaries for completed reads and pauses. A terminal Playwright
  timeout needs one additional clock read. A late reply or timed-out
  request adds cost but never a successful observation. No new browser
  calls, no change to element selection or assertion bindings.
* [The driver](../../../../src/testence/engine/playwright_cdp.py)
  drops these metrics if downstream validation fails.
  [Secondary sessions](../../../../src/testence/engine/secondary_waits.py)
  forward only validated integer counters.
* [Validation](../../../../src/testence/timing_rows.py) checks that the
  counts fit measured samples and returned conditions. At most one
  terminal timeout or late reply per unmatched operation. Read and
  pause times must fit the returned call duration within rounding.
  [Reports](../../../../src/testence/timing_waits.py) include
  `wait_outcomes.row_cost` for fresh measurements, with separate
  measured and unmeasured totals. Invalid costs suppress the breakdown.
  Older rows retain their existing sample counters when available.
* [Remount](../together/remount.py) and [pressure](../together/pressure.py)
  now pass counted, count_index and the operation record through the
  wrapper. The previous signatures would reject those arguments. Check
  that the real pause count agrees with the engine and that each expected
  matched, ambiguous or mismatching condition was recorded.

## Verification so far

Compared per-entry and archive wait summaries and rendered text with the
parent across 85 existing inputs. Of these, 75 contained 2,400 test.waits
records in total. All outputs matched. None included row sample telemetry.
These comparisons cover compatibility only. Ruff passed for 554 files
and two lab scripts. Mypy passed on 160 source files and six touched
modules. AST counted [42 new cases](../../../../tests/test_row_cost.py).
Pytest and live Chromium controls remain unexecuted under the primary
laptop background rules.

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

from testence.timing_waits import WaitOutcomes,wait_row
totals=collections.Counter()
for path in groups[1]:
    rows=metrics.read_raw_run(path)
    f,=z.glob(f"{path.name.split('-pairedcss')[0]}*/**/step-clock.json")
    clocks=json.loads(f.read_text())
    ends=[e for e in rows if e["kind"]=="step.end"]
    assert [r[0] for r in clocks]==[e["seq"] for e in ends] and len(ends)==2450
    events=[e for e in rows if e['kind']=='test.waits' and 'observe_together' in e['by_op']]
    event,=events
    g=event['by_op']['observe_together']
    assert event["case_id"]=="banquets.ru.core-463" and g['n']==2
    assert g['conditions']=={'mismatch':g['outcomes']['ok']} and g['conditions']['mismatch']['n']==2
    old=WaitOutcomes()
    old.observe(event)
    report=wait_row([old],complete=True)
    assert report and "row_cost" not in report and "row_samples" not in report
    found=[]
    for e,(_,ns,own,ops) in zip(ends,clocks,strict=True):
        if e['proof_id']!=event["proof_id"] or e["step"] not in ('s45','s92'):continue
        assert e['status']=='fail' and e["children"]==0 and e['run_id']==path.name
        assertions=[a for a in rows if a['kind']=='assertion' and a['proof_id']==e['proof_id'] and a.get('step')==e['step']]
        assert len(assertions)==len({a['assertion_id'] for a in assertions})==5
        assert all(a["outcome"]=="failed" and a["actual"]=={"error":"mismatch"} for a in assertions)
        found.append(e['step'])
        n,read,errors=ops['get_attribute']
        k,pause,bad=ops['wait_for_timeout']
        assert bad==0 and errors in (0,1) and 0<k<=n and pause+read<=own
        totals.update(reads=n,errors=errors,pauses=k,read_ns=read,pause_ns=pause)
    assert found==["s45","s92"]
    totals.update(tenths=round(10*g['ms']))
print(totals)
print("pause share",round(totals['pause_ns']/1e3/totals['tenths'],3))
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
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence import application,metrics

import subprocess,types
from testence import timing_waits
before=types.ModuleType("testence.old_waits")
before.__package__="testence"
source=subprocess.check_output(["git","show","1de5304c48dfd23fae121cdefc7ab2c5c261743f:src/testence/timing_waits.py"])
exec(compile(source,"old_waits.py","exec"),vars(before))
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85
counts=collections.Counter()
def project(module,events):
    parts=[]
    for event in events:
        part=module.WaitOutcomes()
        part.observe(event)
        parts.append(part)
    all_rows=[module.wait_row([w],complete=True) for w in parts]+[module.wait_row(parts,complete=True)]
    return [(row,module.render_waits(row)) for row in all_rows]
for path in paths:
    events=[e for e in metrics.read_raw_run(path) if e['kind']=='test.waits']
    result=project(timing_waits,events)
    assert project(before,events)==result
    counts.update(inputs=1,with_waits=bool(events),groups=len(events),with_rows=sum(bool(r and 'row_samples' in r) for r,_ in result[:-1]))
print(counts)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_row_cost.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$t='docs/audits/2026-12-23/together'
$files=@("src/testence/engine/playwright_cdp.py","src/testence/engine/row.py","src/testence/engine/secondary_waits.py","src/testence/timing_rows.py","src/testence/timing_waits.py","tests/test_row_cost.py")
$labfiles=@("$t/pressure.py","$t/remount.py")
& .venv/Scripts/ruff.exe format --check --no-cache @labfiles
if($LASTEXITCODE){throw 'lab format'}
& .venv/Scripts/ruff.exe check --no-cache @labfiles
if($LASTEXITCODE){throw 'lab lint'}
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

## Next proof on an authorized host

Check 58 expected failures and all bound fields. Require 390 complete
triples per seed with warmups, no pauses for ready rows and p95 short
remount lag below 40 ms on the burst arm. Inspect read and pause costs
separately. Include delayed replies and unchanged mismatches before
considering any change to polling frequency.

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
$lab="$z/s468-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_row_cost.py tests/test_row_samples.py tests/test_ui_together.py tests/test_wait_outcomes.py tests/test_inspect_timing.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'row controls'}
    $t='docs/audits/2026-12-23/together'
    & $tv -B "$t/pressure.py" *> "$lab/pressure.log"
    if($LASTEXITCODE){throw 'duplicate and permanent mismatch'}
    foreach($seed in 225,226,227){
        & $tv -B "$t/remount.py" --burst --seed $seed *> "$lab/remount-$seed.log"
        if($LASTEXITCODE){throw 'remount'}
    }
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
