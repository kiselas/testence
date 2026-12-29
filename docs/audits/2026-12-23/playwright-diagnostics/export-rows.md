# S8-467 · Reuse private event records during export

27 December 2026. Windows 11, CPython 3.13.11. Testence
`codex/outcome-scopes` against `6c69f29e949421b514729645d20be563567c89c8`.
Archived NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
Same synthetic inputs and case IDs as the [inspection study](inspect-allocation.md).

## Change and scope

[Directory loading](../../../../src/testence/export/_model.py) uses the
[existing disk reader](owned-rows.md) to reconcile freshly decoded events.
Public from_events continues to copy each caller-owned event dictionary.
Subclasses still receive raw rows via their original from_events hook.

[Batch and individual export](../../../../src/testence/export/__init__.py)
still validate the input, mask all records and render optional HTML before
the second [reconciliation](../../../../src/testence/evidence/reconcile.py).
At that boundary the freshly redacted dictionaries are private. Retain them
during normalization. Every plugin except the final one still receives its
own recursively copied JSON data. The final plugin owns the remaining data.
No policy, assurance, attachment or timing settings changed.

## Measurements

Additional peak traced Python allocations in decimal MB for one reconciliation,
averaged across the two or six inputs. Time in ms averages four readings per
input per method, alternating ABBA and BAAB. Each timed interval begins with
fresh top-level event dictionaries already in memory and ends after the input
list is released. Memory tracing ran separately. Ordinary GC was enabled.
These are partial costs. Reading files, masking, constructing the export
tree, plugin serialization and browser execution are outside the interval.

| Events | Peak MB before → after | Mean ms before → after | Faster pairs |
|---|---:|---:|---:|
| 1,000 tests, decoded | 23.945 → 1.459 | 326.17 → 285.39 | 5/8 |
| 1,000 tests, masked | 23.869 → 1.381 | 335.18 → 214.75 | 7/8 |
| NextDish, decoded | 6.119 → 0.180 | 87.95 → 58.72 | 22/24 |
| NextDish, masked | 6.108 → 0.173 | 80.63 → 54.54 | 24/24 |

The 1,000-case masked path saved about 22.49 MB during reconciliation.
Do not add the two rows for a group. The export path already used the
optimized first read. The decoded measurements concern direct calls to
LoadedRun.from_directory. Measure real plugin output separately on an
authorized host before estimating total savings.

## Verification

* Independent reads of seven damaged inputs differed at ledger.damage.ts.
  Repeating the old implementation reproduced the difference. Compare
  both projections from one read per archive, retaining all timestamps.
  The second projection uses another fresh read and one shared redaction
  for both alternatives. No fields are dropped from equality.
* All 85 full models matched both before and after redaction. Masked
  event JSON also matched in order. The 63 damaged retry inputs each
  kept two reruns, one flaky case, one pack and one integrity error.
  Fourteen more archives include mixed negative proof, recorded demos,
  broken serial inputs and torn tails. The mixed control
  `r-20261226-193557-43a9a1` still reports one proven and one stayed_green.
* Two 1,000-case runs `r-20261225-202752-a55b62` and
  `r-20261225-202943-b3043e` retain 996 verified and four violated
  cases apiece. Six NextDish archives retain 20 verified and four
  violated each. Last run `s8295-chad-pairedcss` still has CORE-455
  s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142 outstanding.
* Ruff checked 553 files. Mypy passed on 160 source files and the
  five touched modules. Added [14 controls](../../../../tests/test_export_owned_rows.py)
  and updated [the single-pass probe](../../../../tests/test_export_many.py)
  to require exactly one in-place reconciliation of the masked rows.
  No fresh pytest, plugin output, browser run or release. Primary laptop
  background restrictions apply.

## Reproduce the archive comparison and static checks

Run from D:/Projects/testence-s873. The first script isolates the
per-read timestamps. The next two compare models and measure the
shared operation. Both reference paths use the retained public copy
semantics of from_events and reconcile_events.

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

from testence.evidence.sanitize import recorded_policy, redact_events
from testence.evidence.reconcile import _reconcile, reconcile_events
from testence.export import LoadedRun
def clean_rows(path):
    events=metrics.load_run(path)
    return redact_events(events,recorded_policy(events))
def reconcile(rows,owned):
    return _reconcile(rows,copy_events=False)[0] if owned else reconcile_events(rows)
def original(path):
    return LoadedRun.from_events(metrics.read_raw_run(path),path)

from dataclasses import fields
folders=z/"pytest-full365"
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
        a,b,c=original(path), LoadedRun.from_directory(path),original(path)
        if a!=b:
            print(path.name,a==c,[f.name for f in fields(a) if getattr(a,f.name)!=getattr(b,f.name)])
            print([(e.get("kind"),[k for k in e.keys()|f.keys() if e.get(k)!=f.get(k)]) for e,f in zip(a.events,b.events) if e!=f][:4])
            print(json.dumps(a.events)==json.dumps(b.events))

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

from testence.evidence.sanitize import recorded_policy, redact_events
from testence.evidence.reconcile import _reconcile, reconcile_events
from testence.export import LoadedRun
def clean_rows(path):
    events=metrics.load_run(path)
    return redact_events(events,recorded_policy(events))
def reconcile(rows,owned):
    return _reconcile(rows,copy_events=False)[0] if owned else reconcile_events(rows)
def original(path):
    return LoadedRun.from_events(metrics.read_raw_run(path),path)

def same(path):
    from unittest.mock import patch
    raw=metrics.read_raw_run(path)
    expected=LoadedRun.from_events(raw,path)
    with patch.object(metrics,"read_raw_run",return_value=raw) as read:
        actual=LoadedRun.from_directory(str(path))
        read.assert_called_once_with(path)
    assert actual==expected
    del expected,actual,raw
    rows=clean_rows(path)
    expected=LoadedRun.from_events(rows,path)
    actual=LoadedRun._from_reconciled(reconcile(rows,True),path)
    assert actual==expected
    assert json.dumps(actual.events)==json.dumps(expected.events)
    return application.inspect_run(path)
counts=collections.Counter()
for file in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in file.parts):continue
    if not 'pytest-full155' <= file.parents[3].name <= 'pytest-full365':continue
    path=file.parent
    actual=same(path)
    counts[(actual["reruns"],len(actual["packs"]),len(actual["flaky"]),actual["run_status"],len(actual["integrity_errors"]))]+=1
print(counts,path.name)
assert sum(counts.values())==63
folders=z/"pytest-full365"
extra=collections.Counter()
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    for path in sorted({p.parent for base in folders.glob(tag) for p in base.rglob("run*.jsonl")}):
        actual=same(path)
        extra[(tag,actual["run_status"])]+=1
        if actual.get("negative_proof"):print(path.name,collections.Counter(actual["negative_proof"].values()))
print(extra)
assert sum(extra.values())==14
for group in groups:
    for path in group:
        actual=same(path)
        print(path.name,actual["tests"],actual["assurance"],flush=True)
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

from testence.evidence.sanitize import recorded_policy, redact_events
from testence.evidence.reconcile import _reconcile, reconcile_events
from testence.export import LoadedRun
def clean_rows(path):
    events=metrics.load_run(path)
    return redact_events(events,recorded_policy(events))
def reconcile(rows,owned):
    return _reconcile(rows,copy_events=False)[0] if owned else reconcile_events(rows)
def original(path):
    return LoadedRun.from_events(metrics.read_raw_run(path),path)

import tracemalloc,statistics,time
for group in groups:
    result=collections.defaultdict(list)
    for i,path in enumerate(group):
        raw=metrics.read_raw_run(path)
        clean=redact_events(reconcile_events(raw))
        for label,rows in [("disk",raw),("masked",clean)]:
            for n in range(2):
                owned=bool((i+n)%2)
                fresh=[dict(e) for e in rows]
                tracemalloc.start()
                out=reconcile(fresh,owned)
                peak=tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                result[label,"MB",owned].append(peak/1e6)
                del out,fresh
            for n in (0,1,1,0,1,0,0,1):
                owned=bool((i+n)%2)
                fresh=[dict(e) for e in rows]
                start=time.perf_counter_ns()
                out=reconcile(fresh,owned)
                del fresh
                end=time.perf_counter_ns()
                result[label,"ms",owned].append((end-start)/1e6)
                del out
        del rows,clean,raw
    for label in ("disk","masked"):
        for metric in ("MB","ms"):
            a,b=(result[label,metric,k] for k in (False,True))
            print(len(group),label,metric,len(a),round(statistics.mean(a),4),round(statistics.mean(b),4),round((1-sum(b)/sum(a))*100,2),sum(y<x for x,y in zip(a,b)),flush=True)

'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/export/_model.py","src/testence/export/__init__.py","src/testence/evidence/reconcile.py","tests/test_export_many.py","tests/test_export_owned_rows.py")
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
$lab="$z/s467-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_export_owned_rows.py tests/test_export_many.py tests/test_export.py tests/test_inspection_projection.py tests/test_negative_proof.py tests/test_export_projection.py tests/test_ledger_redaction.py tests/test_redaction_policy.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'export controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
