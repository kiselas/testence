# S8-485 · Reuse sanitization decisions within one failure history

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `f9086ec63d4750198668b5d7cae05f17329bf712`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No browser, UI, plan, claim, CI or release changes.

## Scope of reuse

[History](../../../../src/testence/triage/history.py) creates one short-lived
memo for the candidate records in a single events.json. The
[writer](../../../../src/testence/evidence/writer.py) checks the identity
of the immutable prepared secrets and policy plus the string limit before
each use. A changed scope gets a fresh memo. Mutable policies take the
ordinary path. The memo is separate from ongoing ledger writes.

The [existing sanitizer](../../../../src/testence/evidence/sanitize.py)
always checks the current key and the enclosing name/value rules.
Only unchanged short plain strings can skip repeated text work. JSON
strings, custom string subclasses and clipped or masked values stay out.
The memo stores at most 512 key decisions and 2,048 unchanged strings
before clearing the corresponding collection. It holds no projected
containers. Each event gets a new sanitized value.

## Archived results

Read the [same 32 packs](../collection-guard/pack-history.md) as
[the previous comparison](history-decoder.md). The reader verifies
schema, source, individual event hashes and bindings. Every timed
projection matched the saved bytes, including omissions and order.
Both studies used one warm pair and alternating orders. Times are the
sum of unrounded per-journal medians, in milliseconds, for generating
four histories per journal. Counts were measured outside timed sections.

| Change and corpus | Pairs per journal | Before ms | After ms | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Memo alone, two large journals | 10 | 170.77 | 166.80 | 2.33% |
| Memo alone, six NextDish journals | 10 | 815.62 | 677.87 | 16.89% |
| Both changes, two large journals | 8 | 198.30 | 154.75 | 21.96% |
| Both changes, six NextDish journals | 8 | 907.08 | 727.51 | 19.80% |

Memo alone reduced sanitize_text calls from 1,568 to 599 in the two
large journals and 9,276 to 2,345 in NextDish. On the second large
journal alone the median rose from 84.36 to 86.61 ms. The combined
comparison against `9bfa4f01ce5fa872371fa1e18febf6b35802d69d` measured
the earlier decoder and field set directly alongside the prior history
implementation. It improved all eight medians. Do not add the percentages
from the individual studies. Neither comparison measures total test
time or browser latency.

Outside the timing loop, compared each of 456 candidate projections
(72 large-run and 384 NextDish) with uncached sanitization on the
same input, policy, limit and secrets. Their representations matched.
That comparison includes projected records omitted later for budget.
The two large journals are r-20261225-202752-a55b62 and
r-20261225-202943-b3043e. Latest NextDish run s8295-chad-pairedcss
still has 20 verified cases and violations at CORE-455 s131, CORE-463
s45, CORE-458 s82 and CORE-464 s142. No new UI run ID.

Ruff passed on 572 files, mypy on 161 source files and three touched
files. AST counted [15 new controls](../../../../tests/test_history_memo.py).
Runtime checks covering new secrets, field changes, nested JSON and
policy changes remain pending, as do pytest and Chromium under the
primary laptop background policy. Next profile common passing-test
event preparation, retaining identity, policy, order and all records.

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
sys.path.insert(0,str(p.parent/"collection-guard"))
from archive_history import inputs, project, prior, history
from testence.contracts import document
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="f9086ec63d4750198668b5d7cae05f17329bf712"
old=prior("triage/history",revision)
def count(module,cases,expected):
    calls=collections.Counter()
    original=san.sanitize_text
    def track(value,*a,**kw):
        calls["text"]+=1
        return original(value,*a,**kw)
    with patch.object(san,"sanitize_text",track):
        assert project(module,cases)==expected
    return calls["text"]
for group in groups:
    total=[]
    for root in group:
        cases,expected=inputs(root)
        result=[[],[]]
        for i in range(-1,10):
            for k in (i%2,1-i%2):
                module=(old,history)[k]
                start=perf_counter_ns()
                actual=project(module,cases)
                elapsed=(perf_counter_ns()-start)/1e6
                assert actual==expected
                if i>=0:result[k].append(elapsed)
        a,b=map(median,result)
        c,d=[count(m,cases,expected) for m in (old,history)]
        total.append((a,b,c,d))
        print(root.name,round(a,2),round(b,2),sum(x>y for x,y in zip(*result)),c,d,flush=True)
    a,b,c,d=map(sum,zip(*total))
    print("summed medians",round(a,2),round(b,2),round(100*(1-b/a),2),c,d,flush=True)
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from archive_history import inputs, project, prior, history
from testence.contracts import document
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch
import importlib
san=importlib.import_module("testence.evidence.sanitize")
revision="9bfa4f01ce5fa872371fa1e18febf6b35802d69d"
old=prior("triage/history",revision)
old.loads_document=prior("contracts/document",revision).loads_document
previous=prior("evidence/sanitize",revision)
def checked(cases,expected):
    n=0
    for case,raw in zip(cases,expected,strict=True):
        w=case[0]
        original=w.sanitized
        def compare(value,*,limit=16384,_history=None):
            nonlocal n
            result=original(value,limit=limit,_history=_history)
            if _history is not None:
                assert repr(result)==repr(original(value,limit=limit))
                n+=1
            return result
        with patch.object(w,"sanitized",compare):
            assert history.execution_history(*case).encode()==raw
    return n
for group in groups:
    total=[]
    for root in group:
        cases,expected=inputs(root)
        n=checked(cases,expected)
        result=[[],[]]
        for i in range(-1,8):
            for k in (i%2,1-i%2):
                module,keys=((old,previous._ORDINARY_FIELDS),(history,san._ORDINARY_FIELDS))[k]
                with patch.object(san,"_ORDINARY_FIELDS",keys):
                    start=perf_counter_ns()
                    actual=project(module,cases)
                    elapsed=(perf_counter_ns()-start)/1e6
                    assert actual==expected
                    if i>=0:result[k].append(elapsed)
        a,b=map(median,result)
        total.append((a,b,n))
        print(root.name,round(a,2),round(b,2),sum(x>y for x,y in zip(*result)),n,flush=True)
    a,b,n=map(sum,zip(*total))
    print("summed medians",round(a,2),round(b,2),round(100*(1-b/a),2),n,flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_history_memo.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/writer.py","src/testence/triage/history.py","tests/test_history_memo.py")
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
$lab="$z/s485-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
