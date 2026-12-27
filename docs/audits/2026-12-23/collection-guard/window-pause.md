# S8-460 · End the last pause at the stability boundary

Parent `03a3298bd20b128ab9224c97d92a26f0785cd4c8`, branch
`codex/outcome-scopes`, Windows 11, Python 3.13.11, 27 December 2026.

## Decision

[The oracle](../../../../src/testence/oracle.py) can spend one full
poll interval sleeping even when the [required window](persistence-window.md)
ends between scheduled reads. After a second consecutive match, cap
the next pause at the remaining time to the window edge when it falls
inside that pause. Use the next representable instant above the edge
to avoid ending a fraction early after subtracting the clock origin.
Keep the deadline cap. No extra clock lookup, API write or cached reply.

The closing read must still complete inside the deadline and match.
A mismatch restarts the full window. Keep the existing cadence before
the second match and if the second sample already spans the window.
A point-in-time check has no new pause. The schedule can change what
is observed **after** the requested duration. Set the window to cover
the rollback period the test actually requires.

## What the archive can tell us

63 stable saves in fresh-valid, each with a 180 ms requirement and a
40 ms interval. These are repeats of one synthetic fixture. Total
14,834.7 ms, comprising 1,057.8 ms in first requests, 1,931.9 ms in
last requests, 8,920 ms of nominal pauses and 2,925 ms left for
middle reads, evaluation and scheduling. The 3,494.7 ms total above
the target includes mandatory work.

For a sensitivity estimate keep response costs and the number of calls
fixed. Assign none or all of the unknown remainder before the final
pause. In these two allocations the potential reduction sums to 20.0
and 973.3 ms respectively (0.13% and 6.56% of the observation time).
The latter is optimistic and can include scheduler overshoot. Individual
samples can shift under real load. Neither figure is measured speedup.
The ideal instant-response schedule moves the sixth read from 200 to
180 ms. No projection to a thousand tests or a whole NextDish run.

[Controls](../../../../tests/test_expected_state.py) add nine cases
including large clock origins, response cost, a delayed closing read,
rollback, transport failure and a restarted window. Static checks passed
for 547 files with Ruff and 159 plus the two changed files with mypy.
Python 3.10 parsing found 58 cases in the module. See the [usage
guide](../../../en/testing-a-feature.md) and [Russian version](../../../ru/testing-a-feature.md).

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

$files=@("src/testence/oracle.py","tests/test_expected_state.py")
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
for f in ["src/testence/oracle.py","tests/test_expected_state.py"]:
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
import statistics
stats=[]
for f in sorted(z.glob("pytest-full*/proof0/valid/runs/fresh-valid/run-gw*.jsonl")):
    rows=[json.loads(line) for line in f.read_bytes().splitlines()]
    pair=[e for e in rows if e.get("kind")=="oracle" and e.get("expected",{}).get("stability_ms")]
    if not pair:
        continue
    (oracle,)=pair
    link=oracle["persistence"]
    first,last=[e for e in rows if e.get("kind")=="api.request" and e.get("write_id")==link["write_id"]]
    need=oracle["expected"]["stability_ms"]
    elapsed=oracle["observation"]["elapsed_ms"]
    reads=link["calls"]
    assert last["attempts"]==reads and reads>=3 and need==180
    base=(reads-2)*40
    # Keep response durations and all but the last sleep. Vary unobserved
    # per-poll cost from zero to the remainder of the measured elapsed time.
    cost=elapsed-first["duration_ms"]-last["duration_ms"]-(reads-1)*40
    assert cost>=-0.15
    early=max(0,min(40,base+40-need))
    late=max(0,min(40,base+cost+40-need))
    stats.append((reads,elapsed,first["duration_ms"],last["duration_ms"],cost,early,late))
print("records",len(stats))
for key in (0,3,4,5,6):
    seen=[r for r in stats if not key or r[0]==key]
    print(key,len(seen),[round(sum(v),2) for v in zip(*seen)],[round(statistics.median(v),2) for v in zip(*seen)])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available host

No new live run ID, failure trace or timing claim. Run the existing
HTTP and browser persistence cases as well as controlled wall-clock
pairs. The latter use in-memory responses to isolate sleep scheduling.
Require successful matching windows throughout and inspect the paired
median, tail and call counts for both aligned and unaligned intervals.
Investigate any extra requests on a stable host. Logs stay under outputs.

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
$lab="$z/s460-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_expected_state.py tests/test_expected_state_corpus.py tests/test_persistence.py tests/test_collection_persistence.py tests/test_issued_row.py tests/test_ui_transitions.py tests/test_api_request_evidence.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'persistence controls'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import statistics,subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence import oracle
from testence.api import Response
source=subprocess.check_output(["git","show","03a3298bd20b128ab9224c97d92a26f0785cd4c8:src/testence/oracle.py"]).decode()
scope=vars(oracle).copy()
i=source.index("def _observe_expected_state(")
j=source.index("def _source_path(",i)
exec(compile("from __future__ import annotations\n"+source[i:j],"previous.py","exec"),scope)
arms=[scope["_observe_expected_state"],oracle._observe_expected_state]
def read():
    return Response(200,[("content-type","application/json")],'{"stored":true}')
for window in (180,200):
    state=oracle.ExpectedState.fields("stored",{"stored":True},stability_ms=window)
    elapsed=[[],[]]
    sizes=[[],[]]
    for pair in range(12):
        for arm in ((0,1) if pair%2==0 else (1,0)):
            result=arms[arm](read,state,deadline_ms=600,poll_ms=40)
            assert result.outcome=="passed" and result.stable_reads==result.attempts>=3
            assert result.stable_ms>=window
            elapsed[arm].append(result.elapsed_ms)
            sizes[arm].append(result.attempts)
    print(window,elapsed,sizes)
    print("median ms saved",statistics.median(a-b for a,b in zip(*elapsed)),
          "total calls",list(map(sum,sizes)))
'@ | & $tv -B - $suite $z $p *> "$lab/window.log"
if($LASTEXITCODE){throw 'window comparison'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
