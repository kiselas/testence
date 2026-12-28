# S8-484 · Faster strict JSON reading for failure histories

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `9bfa4f01ce5fa872371fa1e18febf6b35802d69d`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, UI actions, plans, claims, CI or release.

## Observation and decision

The [history assembler](../../../../src/testence/triage/history.py)
validates every line in the selected window, even records belonging
to other tests. Profiling four saved packs from s8295-chad-pairedcss
on the parent showed 3,069 calls to loads_document, 2,972 calls to
is_sensitive_key and 1,929 full key classifications. In that instrumented
pass the reader accounted for 136 ms of 298 ms. In the first large run
it took 84 ms of 147 ms across 3,144 calls. Profiling adds overhead.

The [document reader](../../../../src/testence/contracts/document.py)
now reuses a strict decoder per thread. Construct each object with dict,
checking input and output lengths. Only a duplicate requires a second
scan to identify the first repeated key. The size limit, UTF-8 decoding,
BOM rejection and invalid JSON diagnostics stay in force. Non-finite
numbers from exponent overflow such as 1e309 are now rejected too.
Previously a syntactically valid exponent could become infinity without
calling parse_constant. An invalid ledger row still increments the count
of invalid records even if it would not have matched the current proof.

[Sanitization](../../../../src/testence/evidence/sanitize.py) preclassifies
more fixed history field names under the existing default policy. Custom
sensitive keys retain the full check. No user values enter the fixed set.
A preliminary four-way comparison on the first large journal and last
NextDish journal gave 95.74 / 152.64 ms for the parent, 91.03 / 152.85 ms
for decoder reuse with overflow rejection, 81.02 / 138.80 ms with the
dictionary change and 79.70 / 133.27 ms with the field list too. Use the
final paired measurements below for the implemented variant.

## Final comparison

Reused [the pack reader](../collection-guard/archive_history.py) and the
[32 source-bound histories](../collection-guard/pack-history.md). Inputs
verify prefix and line hashes, offsets, schema and identity. The writer
is deferred and only supplies redaction. No append, UI action or new run.
Every output matched the original events.json bytes on every iteration.
One warm pair and eight alternating timed pairs per archive. Values are
medians for four histories in milliseconds, including the bounded ledger
read and JSON generation, excluding browser, fsync and writing the pack.

| Journal | Parent | Current | Faster pairs / 8 |
| --- | ---: | ---: | ---: |
| r-20261225-202752-a55b62 | 118.80 | 112.16 | 7 |
| r-20261225-202943-b3043e | 100.41 | 83.74 | 7 |
| s8295-chy-pairedcss | 150.56 | 138.29 | 7 |
| s8295-chz-pairedcss | 153.71 | 136.75 | 5 |
| s8295-chaa-pairedcss | 153.19 | 131.25 | 7 |
| s8295-chab-pairedcss | 166.70 | 140.80 | 6 |
| s8295-chac-pairedcss | 169.40 | 136.47 | 6 |
| s8295-chad-pairedcss | 156.68 | 124.33 | 8 |

Summed unrounded medians fell from 219.21 to 195.90 ms on the two
1,000-case journals and from 950.23 to 807.88 ms on six NextDish runs.
That is 10.63% and 14.98% of history construction. A passing test that
never assembles a pack sees no corresponding history saving.

Across 85 archives, both readers returned identical representations on
104,523 raw records and identical rejection types and messages on three
others. Those records do not exercise exponent overflow. Ruff passed on
571 files, mypy on 161 source files and three touched files. AST counted
[21 new cases](../../../../tests/test_history_decoder.py). Pytest and
Chromium remain pending under the primary laptop background policy.
Latest saved NextDish run s8295-chad-pairedcss still has 20 verified cases
and four violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. No new UI ID. Next isolate repeated sanitization within
one history with the same policy and secret set.

## Reproduce from D:/Projects/testence-s873

The profiler section measures the checked-out revision. The original
profile was collected before editing. The paired section loads the pinned
parent independently of the working copy.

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
import cProfile,pstats
for root in [groups[0][0],groups[1][-1]]:
    cases,expected=inputs(root)
    assert project(history,cases)==expected
    pr=cProfile.Profile()
    pr.enable()
    rows=project(history,cases)
    pr.disable()
    assert rows==expected
    pstats.Stats(pr).strip_dirs().sort_stats("cumtime").print_stats(16)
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
old=prior("contracts/document",revision)
previous=prior("evidence/sanitize",revision)
variants=[(old.loads_document,previous._ORDINARY_FIELDS),(document.loads_document,san._ORDINARY_FIELDS)]
for group in groups:
    total=[]
    for root in group:
        cases,expected=inputs(root)
        result=[[],[]]
        for i in range(-1,8):
            for k in (i%2,1-i%2):
                decode,keys=variants[k]
                with patch.object(history,"loads_document",decode),patch.object(san,"_ORDINARY_FIELDS",keys):
                    start=perf_counter_ns()
                    actual=project(history,cases)
                    elapsed=(perf_counter_ns()-start)/1e6
                    assert actual==expected
                    if i>=0:result[k].append(elapsed)
        a,b=map(median,result)
        total.append((a,b))
        print(root.name,round(a,2),round(b,2),sum(x>y for x,y in zip(*result)),flush=True)
    a,b=map(sum,zip(*total))
    print("summed medians",round(a,2),round(b,2),round(100*(1-b/a),2),flush=True)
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
old=prior("contracts/document",revision)
previous=prior("evidence/sanitize",revision)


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

from testence.evidence.writer import ledger_paths
def inspect_line(mod,line):
    try:
        row=mod.loads_document(line)
    except ValueError as exc:
        return ("bad",type(exc).__name__,str(exc))
    return ("ok",repr(row))
results=Counter()
for root in paths:
    for log in ledger_paths(root):
        with log.open("rb") as stream:
            for raw in stream:
                baseline=inspect_line(old,raw)
                actual=inspect_line(document,raw)
                assert actual==baseline
                results[actual[0]]+=1
print(len(paths), results)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_history_decoder.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/contracts/document.py","src/testence/evidence/sanitize.py","tests/test_history_decoder.py")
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
$lab="$z/s484-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
