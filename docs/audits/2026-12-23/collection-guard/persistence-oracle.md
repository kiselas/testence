# S8-457 · Match a persistence observation to its API assertion

Parent `f0319642b909a1625a0b6e825fb9dc148a101e40`, branch
`codex/outcome-scopes`, Windows 11, Python 3.13.11, 27 December 2026.

## Finding and decision

For case `save` the click, `a.visible` and final GET can all have valid
evidence. The separate `a.stored` record still needs a matching API
observation. By inspection the previous common path compared dictionaries
with Python equality and ignored the oracle's source and boolean ok flag.
For example a single call and true compared equal. The ordinary save
could keep its credit despite a contradictory observation.

[Replay](../../../../src/testence/persistence.py) now checks the pair
emitted by [the recorder](../../../../src/testence/oracle.py) before
using either copy for a row or a dependent DELETE. Require both sources
to be API, exact boolean agreement with the outcome, the expected state
object, an explicit actual value on both sides, typed equal values and
links, and the same integer poll count. The existing independent comparison
to the recorded row or issuing read remains. Preserve fresh read checks,
the action, plan, attempt and worker boundaries and execution status.
This cannot detect coordinated edits to both copies or validate arbitrary
user predicates from a clipped body.

[Controls](../../../../tests/test_persistence.py) add ten mutations of
the reference variant to the existing chain suite. Expect unverified
persistence and exactly one remaining required assertion. Additional
mypy checking found a possibly absent guard in the pending write test.
It now asserts presence before reading its error.

## Archived evidence

Reconciled the same input with the previous and current persistence code.
All 63,343 events in 252 saved synthetic runs compared equal after
reconciliation (19.295 s combined). Repeated fixtures across 63 folders
are compatibility checks. They do not represent 1,512 distinct scenarios.
Separately applied each archived UI plan again.

| Directory under pytest-full* | Run ID | Attempt verdicts | UI review errors |
|---|---|---:|---:|
| proof0/valid | fresh-valid | 252 verified | 0 |
| transition0/valid | fresh-valid | 126 verified | 0 |
| test_green_shortcuts_fail_assu0/gaps | fresh-gaps | 882 unverified | 882 |
| test_another_screen_extra_gest0/gaps | fresh-gaps | 252 verified | 252 |

The last four variants per run fail independent transition review despite
local success. See the [review checklist](../../../en/ui-quality.md) and
[Russian checklist](../../../ru/ui-quality.md). No fresh execution, browser
timing, NextDish acceptance or CI change. Ruff passed for 547 files, mypy
for 159 and both changed Python files. Python 3.10 syntax checked. The
49 cases in the edited module are a static count.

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
parent="f0319642b909a1625a0b6e825fb9dc148a101e40"
source=subprocess.check_output(["git","show",parent+":src/testence/persistence.py"])
scope=vars(persistence).copy()
exec(compile(source[source.index(b"def _collection_error("):],"prev.py","exec"),scope)
start=time.monotonic()
for sub in ("proof0/valid","transition0/valid","test_green_shortcuts_fail_assu0/gaps","test_another_screen_extra_gest0/gaps"):
    archives=sorted(z.glob("pytest-full*/"+sub+"/runs/*/run.jsonl"))
    counts=collections.Counter()
    n=links=0
    for f in archives:
        rows=metrics.read_raw_run(f.parent)
        with patch.object(persistence,"persistence_errors",scope["persistence_errors"]):
            before,_=_reconcile(rows,copy_events=True)
        after,_=_reconcile(rows,copy_events=False)
        assert before==after, f
        n+=len(after)
        links+=sum(e["kind"]=="oracle" and bool(e.get("persistence",{}).get("write_id")) for e in after)
        counts.update(e.get("assurance") for e in after if e["kind"]=="test.end")
    print(sub,len(archives),n,links,counts)
print(round(time.monotonic()-start,3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence.metrics import load_run
from testence.contracts import load_plan
from testence.export import LoadedRun
from testence.ui_policy import ui_plan_errors
for sub in ("proof0/valid","transition0/valid","test_green_shortcuts_fail_assu0/gaps","test_another_screen_extra_gest0/gaps"):
    totals=collections.Counter()
    for f in sorted(z.glob("pytest-full*/"+sub+"/runs/*/run.jsonl")):
        plan=load_plan(f.parents[2]/"plan.json")
        errors=ui_plan_errors(LoadedRun.from_events(load_run(f.parent)),plan)
        totals[len(errors)]+=1
    print(sub,totals,errors[:1])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

## Next proof on an available test host

No new pytest run ID or failure trace. Check all 29 chain mutations,
including missing versus null and numeric aliases, then the collection,
issuance and transition fixtures. Use fresh directories under outputs.
Follow up on the method, URL and count of the first retained poll.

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
$lab="$z/s457-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_persistence.py tests/test_collection_persistence.py tests/test_issued_row.py tests/test_ui_transitions.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'persistence controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
