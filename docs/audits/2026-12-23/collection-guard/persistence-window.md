# S8-459 · Evidence for the final matching sequence

Parent `d883c753350ad7761abf663d955803db05c3f0da`, branch
`codex/outcome-scopes`, Windows 11, Python 3.13.11, 27 December 2026.

## Decision

[Polling](persistence-polls.md) kept total attempts and elapsed time.
A single slow GET could appear to cover an entire window on replay.
Neither total separates earlier failures from the final matching sequence.

[ExpectedState](../../../../src/testence/oracle.py) now records consecutive
matches and their span on a successful positive window. The span uses
the existing sample timestamps before predicate evaluation. Keep total
elapsed time, including the final predicate, to the existing tenth of
a millisecond. Reject boolean and nonfinite window inputs before polling.
This change does not adjust polling, deadlines or comparisons.
A matching window on a guarded read also carries the requested duration
on each persistence link. No additional event, request or body.

[Replay](../../../../src/testence/persistence.py) checks for three or more
matches, bounded by the call count excluding an initial transport error.
The sample span must reach the requested duration before rounding and
fit within the rounded total. A missing or inconsistent part of this
record invalidates the API credit. Keep the UI result and execution
status. Failures and inconclusive results do not need a successful span.

Legacy evidence without any new fields is subject to the minimum count
and elapsed time. It cannot prove the final sequence separately. Removal
of all new fields together is indistinguishable from that legacy format.
This checks internal consistency, not authenticity. See the [review
guide](../../../en/ui-quality.md) and [Russian version](../../../ru/ui-quality.md).

## Evidence

Same 252 saved synthetic runs and IDs as [S8-457](persistence-oracle.md).
Reconciled against the parent. All 63,343 events agreed, with 630 verified
and 882 unverified attempts, 4.513 seconds for the comparison. The
63 repeated stable fixtures each requested 180 ms at 40 ms intervals.
One used three calls, 28 used four, 33 used five, one used six.
The median total minus target was 47.0 ms, p95 116.5 ms, sum 3,494.7 ms.
That includes first response and evaluation costs. It is not a forecast
of savings. Evaluate a shorter last pause only after a middle sample.

[Live-side controls](../../../../tests/test_expected_state.py) add six
cases covering a broken sequence and invalid durations. The probe now
checks the writer signature. Existing fixture types were adjusted for
the extra mypy pass. [Replay controls](../../../../tests/test_persistence.py)
add 20 cases covering partial and contradictory evidence, the legacy
bounds and the one-read case. Ruff passed for 547 files, mypy for 159
and the four changed files. Static Python 3.10 parsing counted 49 and
90 cases in the two modules. No new pytest, browser, NextDish or CI run.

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

$files=@("src/testence/oracle.py","src/testence/persistence.py","tests/test_expected_state.py","tests/test_persistence.py")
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
for f in ["src/testence/oracle.py","src/testence/persistence.py","tests/test_expected_state.py","tests/test_persistence.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
    counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
    if f.startswith('tests/'): print(f, sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess, time
from unittest.mock import patch
sys.path.insert(0,str(Path("src").resolve()))
from testence import persistence, metrics
from testence.evidence.reconcile import _reconcile
parent="d883c753350ad7761abf663d955803db05c3f0da"
source=subprocess.check_output(["git","show",parent+":src/testence/persistence.py"])
scope=vars(persistence).copy()
exec(compile(source[source.index(b"def _collection_error("):],"prev.py","exec"),scope)
import statistics
extra=[]
sizes=collections.Counter()
start=time.monotonic()
for sub in ("proof0/valid","transition0/valid","test_green_shortcuts_fail_assu0/gaps","test_another_screen_extra_gest0/gaps"):
    archives=sorted(z.glob("pytest-full*/"+sub+"/runs/*/run.jsonl"))
    counts=collections.Counter()
    n=links=0
    polls=collections.Counter()
    for f in archives:
        rows=metrics.read_raw_run(f.parent)
        with patch.object(persistence,"persistence_errors",scope["persistence_errors"]):
            before,_=_reconcile(rows,copy_events=True)
        after,_=_reconcile(rows,copy_events=False)
        assert before==after, f
        n+=len(after)
        for e in after:
            if e['kind']=='oracle' and (link:=e.get("persistence",{})).get("write_id"):
                calls=link["calls"]
                if (window:=e["expected"].get("stability_ms")) and e["ok"]:
                    sizes[(window,calls)]+=1
                    extra.append(e["observation"]["elapsed_ms"]-window)
                polls["multiple" if calls>1 else "single"]+=1
                polls["folded"]+=max(calls-2,0)
        links+=sum(e["kind"]=="oracle" and bool(e.get("persistence",{}).get("write_id")) for e in after)
        counts.update(e.get("assurance") for e in after if e["kind"]=="test.end")
    print(sub,len(archives),n,links,counts,polls)
print(round(time.monotonic()-start,3))
print(sizes,len(extra),round(sum(extra),1),statistics.median(extra),sorted(extra)[int(len(extra)*.95)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available host

No live failure trace for this change. Check the stable save variant
and the delayed read separately. Require one remaining UI assertion
and an inconsistent stability window reason for damaged samples. Run
the rollback corpus and the collection and issuance controls serially.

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
$lab="$z/s459-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_expected_state.py tests/test_expected_state_corpus.py tests/test_persistence.py tests/test_collection_persistence.py tests/test_issued_row.py tests/test_ui_transitions.py tests/test_api_request_evidence.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'persistence controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
