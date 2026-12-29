# S8-458 · Verify both retained reads of a persistence poll

Parent `683f90c69bf2045d890ff3a5b1d4601acdd41da5`, branch
`codex/outcome-scopes`, Windows 11, Python 3.13.11, 27 December 2026.

## Decision

[The recorder](../../../../src/testence/api.py) checks every call with
ReadGuard while recording. A single call has no attempts field. When the
check polls, the first API request is kept unchanged and the last carries
the total. Replay used the first event for its position and count only.
A changed first method or a different entity could survive a valid last
response. This concerns incomplete or inconsistent saved evidence. The
live guard already rejects a write.

[Persistence review](../../../../src/testence/persistence.py) now
requires a GET on the same recorded URL and no count on the first event,
including the single-read case. Both retained results need a response
with HTTP status and body field or a transport error alone. A first
timeout or HTTP 503 can precede a valid result. A transport error on
the final read still cannot establish a decisive outcome. Existing
digest, worker, attempt, order and [API assertion](persistence-oracle.md)
checks remain. No extra reads or retries. No claim about the content of
unrecorded middle calls or two distinct URLs masked to the same value.

## Verification

Reconciled the [same four archive groups](persistence-oracle.md) against
the parent in 3.344 seconds total. All 63,343 events from 252 saved
synthetic runs agreed, including 882 unverified and 630 verified outcomes.
504 linked observations used one call. 126 used multiple calls with 223
intermediate calls folded. The comparison measures compatibility only.
Repeated fixtures share run IDs fresh-valid and fresh-gaps. The separate
UI review remains necessary to reject other screens or extra gestures.

[Regressions](../../../../tests/test_persistence.py) cover seven damaged
first requests across delayed and stable, two temporary failures and
five malformed single calls with recomputed final links. Ruff passed for
547 files, mypy for 159 and both touched modules. Parsed as Python 3.10.
70 cases by source inspection, 21 added. No new pytest or browser run,
failure trace or release. No changes to NextDish or CI.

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

$files=@("src/testence/persistence.py","tests/test_persistence.py")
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
for f in ["src/testence/persistence.py","tests/test_persistence.py"]:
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
import subprocess, time
from unittest.mock import patch
sys.path.insert(0,str(Path("src").resolve()))
from testence import persistence, metrics
from testence.evidence.reconcile import _reconcile
parent="683f90c69bf2045d890ff3a5b1d4601acdd41da5"
source=subprocess.check_output(["git","show",parent+":src/testence/persistence.py"])
scope=vars(persistence).copy()
exec(compile(source[source.index(b"def _collection_error("):],"prev.py","exec"),scope)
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
                polls["multiple" if calls>1 else "single"]+=1
                polls["folded"]+=max(calls-2,0)
        links+=sum(e["kind"]=="oracle" and bool(e.get("persistence",{}).get("write_id")) for e in after)
        counts.update(e.get("assurance") for e in after if e["kind"]=="test.end")
    print(sub,len(archives),n,links,counts,polls)
print(round(time.monotonic()-start,3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available test host

Expect invalid initial fresh read on a damaged first request, one
required UI assertion remaining, and verified on a resolved transient
error. Keep the final API check independent of the UI. Next investigate
whether the retained poll count can support a claimed stability window.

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
$lab="$z/s458-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_persistence.py tests/test_collection_persistence.py tests/test_issued_row.py tests/test_ui_transitions.py tests/test_api_request_evidence.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'persistence controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
