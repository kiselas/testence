# S8-479 · Split observations and contradictory UI evidence

27–28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `87e6c4cd731640d9848927178506794d6542a7fb`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, approved plan, claim IDs, assertion IDs,
CI settings or release.

## Findings and changes

[The sampler](../../../../src/testence/engine/row.py) already detects
fields that matched across different observations and reports a total
in test.waits. The failure itself only listed the fields that missed
on the last complete sample. On split failures only, [SplitRow](../../../../src/testence/engine/protocol.py)
carries that last list to [expect_together](../../../../src/testence/dsl/steps.py).
The exception and step.end error now explain that each field matched
separately. No earlier field outcome is substituted. No extra reads,
clock lookups, changes to the deadline or raw DOM data. A late reply,
an ambiguous observation or an unconfirmed count cannot supply matches
for this diagnostic. The engine can still return a plain list.

[The assurance reader](../../../../src/testence/assurance.py) previously
validated each member and the overall step status, but allowed a failed
count alongside a passing child. A label and button state on the same
target could disagree about ambiguity even though duplicate detection
runs on the unfiltered address. These contradictions could leave false
partial evidence inside a failed step.

[One consistency check](../../../../src/testence/together.py) now runs
on responses with failures in both the DSL and the evidence reader.
Inconsistent adapter output produces an exception and inconclusive
observations for the entire group. Conflicting saved observations lose
all bindings from that group and supply a rejection reason to assurance.
An independent heading can pass when the row check fails. A button can
still have the expected label and the wrong enabled state.
See the [English](../../../en/evidence-schema.md) and
[Russian](../../../ru/evidence-schema.md) schema notes.

## Archived evidence and pending checks

Compared parent and new ui_steps over the same event objects in the
existing negative-control index. 85 archives, 104,526 events and 2,343
indexed buckets retained all 5,930 assertion bindings to the exact same
5,882 step objects. The two large archives were
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`.
The [six NextDish archives](reader-clock.md) `s8295-ch{y,z,aa,ab,ac,ad}-pairedcss`
include CORE-463 s45 and s92. All 12 groups retained 48 failed text
checks and 12 failed count checks with mismatch. These archives cannot
establish which fields matched earlier in the wait. No retroactive
split label. No evidence that these recorded failures were contradictory.

Ruff passed on 565 files, mypy on 160 source files and eight touched
modules after ordering imports and typing local test doubles, counters
and optional reports. Added 8 [counted list cases](../../../../tests/test_ui_list.py)
and 14 [group cases](../../../../tests/test_ui_together.py). Strengthened
11 parameter cases for [sampling](../../../../tests/test_row_samples.py)
and the existing live split test. Counts by source, no pytest collection.
No background pytest or Chromium on the primary laptop. No new UI ID.
Latest s8295-chad-pairedcss still has 20 verified cases and four
violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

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
from testence import assurance
import subprocess
revision="87e6c4cd731640d9848927178506794d6542a7fb"
old=ModuleType("testence.parent_assurance")
old.__package__="testence"
sys.modules[old.__name__]=old
exec(compile(subprocess.check_output(["git","show",revision+":src/testence/assurance.py"]),"parent_assurance.py","exec"),vars(old))
summary=Counter()
observations=Counter()
for path in paths:
    run=LoadedRun.from_directory(path)
    summary.update(archives=1,events=len(run.events))
    for events in controls._UIIndex(run)._group().values():
        before=old.ui_steps(events)
        after=assurance.ui_steps(events)
        assert before.keys()==after.keys() and all(before[k] is after[k] for k in before)
        summary.update(groups=1,steps=len({id(v) for v in after.values()}),bound=len(after))
        for e in events:
            if e['kind']=='step.end' and (e.get('operation') or {}).get('method')=='expect_together':
                summary.update(grouped_steps=1)
            if e['kind']=='assertion' and isinstance(e.get("expected"),dict) and e["expected"].get("together"):
                summary.update(grouped_fields=1,bound_fields=int(e["assertion_id"] in after))
                observations[(e["expected"]["check"],e["outcome"],e["actual"].get("error"))]+=1
print(summary,observations)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess, ast, math
for f in ("test_row_samples","test_ui_list","test_ui_together"):
    path="tests/"+f+".py"
    parent=ast.parse(subprocess.check_output(["git","show","87e6c4cd731640d9848927178506794d6542a7fb:"+path]))
    old={n.name for n in parent.body if isinstance(n,ast.FunctionDef)}
    tests=[n for n in ast.parse(Path(path).read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in old]
    print(path,sum(math.prod(len(d.args[1].elts) for d in n.decorator_list) for n in tests))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/protocol.py","src/testence/engine/row.py","src/testence/dsl/steps.py","src/testence/together.py","src/testence/assurance.py","tests/test_ui_together.py","tests/test_ui_list.py","tests/test_row_samples.py")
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

## Next serial proof on an authorized lab host

Verify the injected contradictions, separate and joint matches, raw
ambiguity, remounts, negative controls and both timing paths.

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
$lab="$z/s479-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_ui_list.py tests/test_negative_ui.py tests/test_negative_actions.py tests/test_ui_policy.py tests/test_scan_arms.py tests/test_row_cost.py tests/test_row_samples.py tests/test_ui_together.py tests/test_wait_outcomes.py tests/test_inspect_timing.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'row controls'}
    $t='docs/audits/2026-12-23/together'
    & $tv -B "$t/pressure.py" *> "$lab/pressure.log"
    if($LASTEXITCODE){throw 'duplicate and permanent mismatch'}
    foreach($seed in 225,226,227){
        & $tv -B "$t/remount.py" --burst --seed $seed *> "$lab/remount-$seed.log"
        if($LASTEXITCODE){throw 'remount'}
    }
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
