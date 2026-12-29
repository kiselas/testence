# S8-442 · Identity of virtual clock calls

27 December 2026 on Windows 11 with Python 3.13.11. Testence
`codex/outcome-scopes` after `799ce06`. NextDish synthetic checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No browser execution,
new run, timing claim or change to application code or CI.

## Why this matters

[Clock review](../../../../src/testence/assurance.py) used ordinary
equality of individual fields with a default of null. Thus an integer
attempt 1 could be paired with true or 1.0, and a missing proof ID with
null. Even two identical malformed scopes could be accepted.

Validate the first clock start using the same identity rules as assertion
proof. Compare the typed scope at every completion and following clock
start. Preserve exact step ID, dispatch, ticks and per-operation browser
context checks. One test may legitimately operate clocks on two devices.
See the [English contract](../../../en/evidence-schema.md) and
[Russian contract](../../../ru/evidence-schema.md).

The caller still selects a single attempt. The helper does not establish
whether a particular device was supposed to change time, whether other
operations occurred outside the DSL or whether the app reacted correctly.

## Archived checks

[CORE-341](../together/clock.md) under `$suite/runs/nd058-<number>/run.jsonl`.
In runs 463, 470 and 476 selecting by attempt_id alone also included
other cases. Select by worker, test, case, variant, attempt and proof
within each run. This scopes the input before clock review.

In 427, 436, 440, 457, 463, 470 and 476, the old and new readers returned
identical start records for all 35 calls across the seven attempts.
Each had two browser contexts and five calls in order, two installs,
one run_for and two fast_forwards. Each still had 34 passing assertions
and one failure at `table-service.ru.core-341.reload`, without a step ID.
These archives show compatibility only.

[29 new cases](../../../../tests/test_clock_scope.py) include a mismatched
completion, a changed identity between calls, invalid first anchors,
sparse legacy fields and a distinct closing step. Pending execution.
Ruff format and lint passed across 526 files. Mypy passed on src and
scripts (157 files) and on the two edited Python files. Python 3.10 grammar
and diff checks passed.

## Reproduce from the worktree root

Console only, saved synthetic evidence.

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
import subprocess
from types import ModuleType
from testence.assurance import clock_steps
from testence.metrics import read_raw_run
old=ModuleType("testence.before442")
old.__package__="testence"
exec(compile(subprocess.check_output(["git","show","799ce06:src/testence/assurance.py"]),"prior.py","exec"),old.__dict__)
for number in [427,436,440,457,463,470,476]:
    run=suite/"runs"/f"nd058-{number}"
    events=read_raw_run(run)
    def key(e):
        return tuple(e.get(k) for k in ("worker","test","case_id","variant_id","attempt_id","proof_id"))
    owners={key(e) for e in events if e.get("operation",{}).get("method","").startswith("clock_")}
    assert len(owners)==1
    subset=[e for e in events if key(e) in owners]
    before=old.clock_steps(subset)
    after=clock_steps(subset)
    assert before==after
    print(number,len(after),[x["operation"]["method"] for x in after],
        len({x["operation"]["browser_context"] for x in after}),
        collections.Counter(e.get("outcome") for e in subset if e["kind"]=="assertion"),[(e.get("assertion_id"),e.get("step")) for e in subset if e.get("outcome")=="failed"][:2])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/assurance.py","tests/test_clock_scope.py")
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
for f in ["src/testence/assurance.py","tests/test_clock_scope.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

Pending serial proof on an authorized host. Fresh directory for logs.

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
$lab="$z/s442-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_clock_scope.py tests/test_step_operation.py tests/test_assurance_scope.py tests/test_dsl_soft_tabs_clock.py tests/test_ws_gate.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'clock scope'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
