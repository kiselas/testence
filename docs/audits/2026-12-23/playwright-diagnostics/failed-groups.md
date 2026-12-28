# S8-480 · Locate costly failed expect_together steps

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `e3978702e9eebef1bcb01b12da6fa5838b817aee`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
Offline reporting only. No application, plan, claim, assertion, browser,
CI or release changes.

## How to use it

Run `testence timing RUN --top 5` or `testence inspect RUN --timing`.
A saved-run comparison retains both rankings. See the [English](../../../en/reference.md)
and [Russian](../../../ru/reference.md) reference.

The slowest steps overall can crowd out failing groups. Aggregate waits
cannot identify individual attempts. [Timing](../../../../src/testence/timing.py)
now counts failed grouped step ends during its existing pass. Only
when present, [the ranking](../../../../src/testence/timing_groups.py)
examines the same reconciled events in memory. There is no extra disk
read or new observer on the browser path.

* Each failed leaf contributes its duration once. This includes field
  assertions, waiting and failure diagnostics. Never sum this with
  parent steps, phase time or wait totals. No change to proof decisions.
* Validate the leaf with the [existing UI rules](group-integrity.md).
  The return condition with a duplicate is ambiguous, including mixed
  failures. Other returned failures are mismatches. Raised observations
  with inconclusive fields are unavailable. Ignore free-form messages.
* Keep the current attempt and up to eight observations per worker.
  A write or nested step invalidates the candidate. Missing bindings
  or unsafe references count as omitted. Damaged profiles, unmatched
  attempt boundaries, unknown workers or non-increasing step.end
  sequence numbers withhold the ranking. The report checks local
  evidence for attribution and does not certify the surrounding plan.
* Return only counters, durations, fixed labels and bounded references
  in this section. The ordinary timing document has its own test labels.
  Keep the first examples on ties, all totals independent of the limit.

## Archived verification

Compared the previous projection against all existing fields from
85 archives containing 104,526 reconciled events. All matched.
No new section on 79 archives, including the two 1,000-case runs
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`.
Checked timing against inspection, limiting to one example and the
ledger's raw leaf durations on [six NextDish runs](reader-clock.md).
Also compared the last two reports together. Each module has
7,149 events. Each failed group has five fields and is counted once.

| s8295-ch suffix | Failed leaf sum ms | Extra pass median ms |
| --- | ---: | ---: |
| y | 20,032.3 | 7.175 |
| z | 20,020.3 | 8.703 |
| aa | 20,026.0 | 8.384 |
| ab | 20,021.6 | 8.939 |
| ac | 20,023.5 | 7.444 |
| ad | 20,017.4 | 9.157 |

One warm pass followed by twelve measurements of attribution only.
Across these six independent archived runs s45 accounted for 60,071.3 ms
and s92 for 60,069.8 ms. Both belong to CORE-463. All twelve results
were mismatches. In `s8295-chad-pairedcss`, inspect controller seq=5219
(s92, 10,009.0 ms) and seq=5093 (s45, 10,008.4 ms). No inference of
savings or timeout changes from these data.

Ruff passed on 567 files. Mypy passed on 161 source files and three
touched modules. AST counted [30 cases](../../../../tests/test_timing_groups.py).
No background pytest or Chromium on the primary laptop. No new UI ID.
The last module still has 20 verified cases and four violations at
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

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
from testence.timing_groups import failed_groups
from statistics import median
from time import perf_counter_ns
import subprocess
revision="e3978702e9eebef1bcb01b12da6fa5838b817aee"
old=ModuleType("testence.parent_timing")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/timing.py"]),"parent_timing.py","exec"),vars(old))
totals=Counter()
observed=[]
for path in paths:
    events,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
    before=old._from_reconciled(path,events,ends)
    current=timing._from_reconciled(path,events,ends)
    assert {k:v for k,v in current.items() if k!="failed_groups"}==before
    totals.update(files=1,events=len(events))
    if path not in groups[1]:
        assert "failed_groups" not in current
        continue
    report=current["failed_groups"]
    failed={e['seq']:e for e in events if e['kind']=='step.end' and e.get('status')=='fail' and (e.get('operation') or {}).get('method')=='expect_together'}
    assert report["n"]==2 and report["omitted"]==0 and set(failed)=={5093,5219}
    assert [r["seq"] for r in report["rows"]]==sorted(failed,key=lambda k:-failed[k]["duration_ms"])
    for row in report['rows']:
        end=failed[row["seq"]]
        assert end["case_id"]=="banquets.ru.core-463" and end["children"]==0
        assert row==dict(worker="controller",step=end["step"],seq=end["seq"],self_ms=end["duration_ms"],reason="mismatch",fields=5)
        totals[row["step"]]+=round(10*row["self_ms"])
    assert report["self_ms"]==round(sum(e["duration_ms"] for e in failed.values()),1)
    assert report["by_reason"]["mismatch"]=={"n":2,"self_ms":report["self_ms"]}
    assert application.inspect_run(path,include_timing=True)["timing"]==current
    top=timing._from_reconciled(path,events,ends,profile_limit=1)["failed_groups"]
    assert top=={**report,"rows":report["rows"][:1]}
    timings=[]
    for i in range(13):
        t=perf_counter_ns()
        output=failed_groups(events,15,2,{"controller"})
        if i:timings.append((perf_counter_ns()-t)/1e6)
        assert output==report
    observed.append(current)
    print(path.name,report["self_ms"],round(median(timings),3),flush=True)
pair=timing.compare(*observed[-2:])
for label,run in zip(("before","after"),observed[-2:]):
    assert pair[label]["failed_groups"]==run["failed_groups"]
    assert f"{label} failed expect_together x2" in timing.render(pair,top=1)
print(totals)
print([l for l in timing.render(observed[-1]).splitlines() if 'failed expect_together' in l or 'fields  s' in l])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_groups.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing.py","src/testence/timing_groups.py","tests/test_timing_groups.py")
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

## Next serial proof on an authorized lab host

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
$lab="$z/s480-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
