# S8-483 · Time the settle call inside a failure pack

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `e4a4b5c66cb400714845ac3f92ad54ab6bd646e5`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No UI, plan, claim, CI or release changes.

## Reason and contract

[Six runs of CORE-455](attempt-scopes.md) had a median 544.65 ms
capture and a single 381.70 ms median settle call somewhere in each
attempt. A test can also call settle before it fails. An operation count
or a matching duration cannot establish ownership.

The [pytest runner](../../../../src/testence/pytest_plugin.py) passes its
existing per-attempt diagnostics to the
[pack assembler](../../../../src/testence/triage/pack.py). Measure the
existing settle with a monotonic clock. No extra browser operation, timeout
change or change in capture order. The pack still records page_settled.
The timed sample belongs only to test.end and never changes the verdict.
A false result remains distinct from a missing measurement. Later errors
can leave a sample on a failed pack. An exception in settle itself
propagates through the original handler, without a fabricated result.

[Attempt accounting](../../../../src/testence/timing_attempts.py) checks
the boolean, precision and enclosing duration, then sums integer tenths.
A damaged sample suppresses the optional breakdown while preserving an
independently valid capture total. An unknown capture total suppresses the
breakdown too. [Timing](../../../../src/testence/timing.py) reports the
measured subtotal and counts of settled, unconfirmed and unmeasured
calls among saved and failed captures. The subtotal overlaps the capture
and potentially the operation ledger.

See [English schema](../../../en/evidence-schema.md),
[Russian schema](../../../ru/evidence-schema.md),
[English reporting](../../../en/reference.md) and
[Russian reporting](../../../ru/reference.md).

## Evidence and outstanding checks

85 archive comparisons against the parent on 104,526 reconciled events.
All timing objects, aggregate worker objects, default text and text from
comparing each run with itself matched. Eight attempt summaries were
unavailable in both revisions. None of the 223 saved or failed captures
contained direct measurements. This checks compatibility only.

Latest saved NextDish run `s8295-chad-pairedcss` has 20 verified cases and
four violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464
s142. Direct cost at CORE-455 remains unknown. No new UI run ID or speed
claim. Ruff passed for 570 files and mypy for 161 source files and the
five changed Python files. AST counted [23 controls](../../../../tests/test_pack_settle.py).

Pytest, live Chromium and runner latency checks remain pending under the
primary laptop background policy. The first command in the serial lab
runs a real pytest failure on a data page. It requires both the explicit
wait and the pack wait in the attempt, one timed pack sample and agreement
with pack.json and the worker report. The live log prints the run name,
total capture and nested settle time. After that gate, collect six paired
NextDish runs on an authorized local host, preserving the current timing
and assurance contracts. Check misses as well as medians before deciding
whether a change to the browser path is justified.

## Reproduce the compatibility check from D:/Projects/testence-s873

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
from statistics import median
from time import perf_counter_ns
import subprocess
revision="e4a4b5c66cb400714845ac3f92ad54ab6bd646e5"
def previous(name):
    old=ModuleType("testence.parent_"+name)
    old.__package__="testence"
    sys.modules[old.__name__]=old
    source=subprocess.check_output(["git","show",revision+":src/testence/"+name+".py"]).decode()
    source=source.replace("from .timing_attempts import","from .parent_timing_attempts import")
    exec(compile(source,"parent_"+name+".py","exec"),vars(old))
    return old
previous("timing_attempts")
old=previous("timing")
old_aggregate=previous("timing_aggregate")
from testence import timing_aggregate
totals=Counter()
for path in paths:
    raw=metrics.read_raw_run(path)
    assert old_aggregate.aggregate(raw)==timing_aggregate.aggregate(raw)
    events,ends=_reconcile(raw,copy_events=False)
    before=old._from_reconciled(path,events,ends)
    current=timing._from_reconciled(path,events,ends)
    assert current==before and timing.render(current)==old.render(before)
    assert timing.render(timing.compare(current,current))==old.render(old.compare(before,before))
    caps=[e["failure_capture"] for e in events if e.get("kind")=="test.end" and e.get("failure_capture",{}).get("status") in ("saved","failed")]
    assert all("settle" not in c for c in caps)
    totals.update(reports=1,events=len(events),captures=len(caps),unavailable=int(current["attempt_timing"] is None))
print(totals)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_pack_settle.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/pytest_plugin.py","src/testence/triage/pack.py","src/testence/timing.py","src/testence/timing_attempts.py","tests/test_pack_settle.py")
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

## Next serial proof on an authorized host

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
$lab="$z/s483-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
