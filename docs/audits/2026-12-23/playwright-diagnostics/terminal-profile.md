# S8-450 · Reliable wait totals in the pytest terminal

27 December 2026, Windows 11, CPython 3.13.11. Testence branch
`codex/outcome-scopes`, parent `57714c6`. NextDish synthetic checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser,
NextDish changes, CI job or release.

## What failed

At the end of pytest, the [controller](../../../../src/testence/pytest_plugin.py)
reconstructed the wait totals from a logical run. A single merged run.end
could conceal a missing worker end. It also failed to reflect some errors
found during reconciliation. All 63 saved retry ledgers with the
`shared_pack` integrity error printed an apparently complete operation
breakdown at this step.

The [terminal reader](../../../../src/testence/_terminal_profile.py) keeps
the physical end records and consumes the reconciled events once for step
ranking and wait diagnostics. Each observed participant needs one start and
one end. Check a declared worker count when present. Suppress wait totals
on inconsistent samples, synthetic outcomes, crashes, incomplete records
or integrity errors. Keep the profile visible. A normal failed assertion
still admits balanced measurements. Live serial waits and execution or
assurance verdicts have the same contract. This change only addresses
terminal reconstruction. It does not certify coverage of all operations
or detect a completely absent shard when there is no inventory or count.

[Reconciliation](../../../../src/testence/evidence/reconcile.py) avoids
building fallback display names when present. [Profiling](../../../../src/testence/profiling.py)
allocates a lifecycle accumulator only on first use of each group.

## Replay of existing sanitized archives

* Compared normalized events, physical ends and step profiles on all
  85 runs. Both scale runs (1,000 cases each, four workers, 996 verified,
  four violated each) and six NextDish runs retained identical wait output.
  The last NextDish archive was `s8295-chad-pairedcss`. Open failures
  remain CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
* All 63 shared-pack retries now show a warning. Among 14 additional
  runs, seven damaged ledgers and one further failed recording also
  show a warning. The other six retained their original output.
* Initial stage samples on `r-20261225-202752-a55b62` and
  `r-20261225-202943-b3043e` spent 1,105 and 865 ms reading, validating
  and ordering rows out of 1,470 and 1,316 ms overall. A callback inside
  reconciliation added 8.31% on the four-worker group and was discarded.
  The first post-reconciliation version saved 0.76% on that group and
  took 1.65% longer on NextDish.
* Final paired measurement below. Each archive uses three alternating
  ABBA/BAAB blocks with fresh top-level row copies. Time includes
  reconciliation, ranking and wait rendering. It excludes reading,
  copying inputs, printing and browser time. The sign varied between
  revisions and blocks. Treat this as a correctness change with an
  inconclusive performance effect.

| Group | Parent ms | Candidate ms | Less time | Faster blocks |
| --- | ---: | ---: | ---: | ---: |
| 2 × 1,000 cases | 4512.254 | 4242.236 | 5.98% | 4/6 |
| 6 × NextDish | 2646.787 | 2604.677 | 1.59% | 11/18 |

The [21 controls](../../../../tests/test_terminal_profile.py) are authored
and unexecuted. Ruff format and lint passed across 537 files. Mypy passed
for 158 source files and the five changed Python files. Python 3.10 syntax
and diff checks passed. The archive comparison below uses the parent
revision and ignored local evidence. Run from the checkout root.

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
import time,subprocess
from types import ModuleType
from testence import metrics, profiling
from testence._terminal_profile import terminal_profile,_PARTIAL
from testence.timing_waits import WaitOutcomes,render_waits,wait_row
prior=ModuleType("testence.evidence.before450")
prior.__package__="testence.evidence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","57714c6:src/testence/evidence/reconcile.py"]),"prior.py","exec"),prior.__dict__)
oldprof=ModuleType("testence.before450")
oldprof.__package__="testence"
sys.modules[oldprof.__name__]=oldprof
exec(compile(subprocess.check_output(["git","show","57714c6:src/testence/profiling.py"]),"oldprof.py","exec"),oldprof.__dict__)
def baseline(raw):
    events=prior._reconcile(raw,copy_events=False)[0]
    profile=oldprof.summarize(events,limit=3)
    w=WaitOutcomes()
    for e in events:
        if e["kind"]=="test.waits":w.observe(e)
        elif e["kind"] in ("ledger.damage","worker.crash") or e.get("synthetic"):w.invalid=True
    return profile,render_waits(wait_row([w],complete=profile["run_end_seen"]))
def candidate(raw):
    return terminal_profile(raw,include_waits=True)
for ds in groups:
    total=[0.,0.]
    faster=0
    for i,path in enumerate(ds):
        src=metrics.read_raw_run(path)
        from testence.evidence.reconcile import _reconcile
        assert prior._reconcile(src,copy_events=True)==_reconcile(src,copy_events=True)
        times=[0.,0.]
        expected=None
        for n in range(3):
            block=[0.,0.]
            for j in ((0,1,1,0) if (i+n)%2==0 else (1,0,0,1)):
                raw=[e.copy() for e in src]
                fn=(baseline,candidate)[j]
                t=time.perf_counter_ns()
                report=fn(raw)
                block[j]+=(time.perf_counter_ns()-t)/1e6
                if expected is not None:assert report==expected,(path.name,report[1]==[_PARTIAL])
                expected=report
                del raw
            times=[a+b for a,b in zip(times,block)]
            faster+=block[1]<block[0]
        total=[a+b for a,b in zip(total,times)]
        print(path.name,report[0]["steps"],len(report[1]),[round(t,1) for t in times],flush=True)
    print([round(t,3) for t in total],round(100-100*total[1]/total[0],2),faster,len(ds)*3,flush=True)
def review(path):
    raw=metrics.read_raw_run(path)
    assert prior._reconcile(raw,copy_events=True)==_reconcile(raw,copy_events=True)
    prof,lines=baseline([r.copy() for r in raw])
    current,output=candidate([r.copy() for r in raw])
    assert current==prof
    assert terminal_profile([r.copy() for r in raw],include_waits=False)==(prof,[])
    events=prior._reconcile(raw,copy_events=False)[0]
    end=events[-1]
    codes=tuple(e["code"] for e in end.get("integrity_errors",[]))
    partial=output==[_PARTIAL]
    if codes or end.get('run_status')=="incomplete" or any(e.get("synthetic") for e in events):
        assert partial,path
    assert partial or output==lines
    return end.get('run_status'),codes,len(lines),partial
counts=collections.Counter()
for file in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in file.parts):continue
    if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
    path=file.parent
    counts[review(path)]+=1
print(sum(counts.values()),counts)
counts.clear()
folders=z/"pytest-full365"
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
        counts[review(path)]+=1
print(sum(counts.values()),counts)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/_terminal_profile.py","src/testence/pytest_plugin.py","src/testence/evidence/reconcile.py","src/testence/profiling.py","tests/test_terminal_profile.py")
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
for f in ["src/testence/_terminal_profile.py","src/testence/pytest_plugin.py","src/testence/evidence/reconcile.py","src/testence/profiling.py","tests/test_terminal_profile.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof

Run the following sequentially on an authorized interactive host. Background
pytest and browser jobs are disabled on the coordinator. Keep logs in the
fresh ignored lab folder. The next performance investigation should separate
decoding, integrity validation and ordering costs for worker ledgers while
retaining exact manifest, duplicate-ID and torn-tail diagnostics.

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
$lab="$z/s450-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_terminal_profile.py tests/test_profiling.py tests/test_wait_outcomes.py tests/test_inspect_timing.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_parallel_evidence.py tests/test_reconcile_variants.py tests/test_profile_ranking.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'terminal controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
