# S8-446 · Counting field observations without a separate timer

27 December 2026 on Windows 11 with Python 3.13.11. Testence
`codex/outcome-scopes` against `4fde963`, synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser,
change to application, CI, claims, assertion policy or timeouts.

## Why an explicit marker

The [field optimization](field-sample.md) removed the separate read
on eligible steps. Without an explicit source the old timing reader
correctly treats an absent clock as missing data. In fact all 612
pre-change field checks in the paired CSS archives already have a
well-shaped text-free fingerprint and matching operation boundaries.
Inferring the optimization from the shape would falsely credit every
one of them.

[Actions](../../../../src/testence/dsl/steps.py) records
`fingerprint_source="visible_value"` on successful ends where the
field returned a diagnostic in the same sample. Includes empty and
failed diagnostics. [Timing](../../../../src/testence/timing_fingerprints.py)
checks method, producer, dispatch pair, typed scope, leaf status,
exclusivity with a separate timer or stored baseline and the
[shared fingerprint shape](../../../../src/testence/engine/_fingerprint.py)
used by [Playwright](../../../../src/testence/engine/playwright_cdp.py).

`inline_fields` is an optional breakdown of `inline` by count, empty
and errors. No field contents or labels enter the breakdown. Inline
time remains inside the assertion. A measured zero is still a separate
read. Unknown or contradictory metadata makes the timing partial.
Diagnostic metadata never establishes UI proof.

## Archive comparison

Compared complete JSON documents and text output from timing.load and
timing.render with the parent for all eight existing runs. All matched.
No new marker in any of the 612 eligible pre-change steps. The parent
and candidate both classified the following as unmeasured.

| Runs | Cases per run | Unmeasured total | Invalid |
| --- | ---: | ---: | ---: |
| r-20261225-202752-a55b62 and r-20261225-202943-b3043e | 1000 | 5992 | 0 |
| s8295-ch{y,z,aa,ab,ac,ad}-pairedcss | 24 | 11520 | 0 |

All eight summaries remain partial. Last archive s8295-chad-pairedcss
retains CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Next Playwright hypothesis

The same clocks show 180 successful bound enabled/disabled steps,
102 disabled and 78 enabled. All have a visible check before the state
and a second visibility read afterwards. Across 3,848.2 ms of steps,
180 wait_for calls account for 954.805 ms, 180 is_visible calls for
462.803 ms, 180 diagnostic input_value calls for 528.185 ms. The
56 wait_for_timeout calls account for 980.055 ms. Other command names
are not resolved by this clock. No change to these checks in this patch.
Investigate pairing the final visibility observation with a fresh
fingerprint using the native Playwright visibility predicate. A hidden
duplicate must still be rejected. Check disappearing controls, transient
disablement, fieldsets and inherited aria-disabled before adoption.

## Verification

Ruff checked formatting and lint on 531 files. Mypy passed on src/scripts
(157 files) and seven changed Python files. Python 3.10 syntax, both
JavaScript syntax checks and diff checks passed. The [27 timing cases](../../../../tests/test_field_timing.py),
[27 field controls](../../../../tests/test_field_sample.py) and
[paired browser study](../../../../bench/field_sample.py) await an
authorized host. The benchmark now verifies complete diagnostic
accounting outside each timed interval. Archives were read directly
from the following paths. Console results only.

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
from testence.kernels import reference
from testence.evidence.writer import ledger_paths
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
import subprocess
from types import ModuleType
from unittest.mock import patch
prior=ModuleType("testence.before446")
prior.__package__="testence"
sys.modules[prior.__name__]=prior
exec(compile(subprocess.check_output(["git","show","4fde963:src/testence/timing_fingerprints.py"]),"prior.py","exec"),prior.__dict__)
for folders in groups:
    counts=collections.Counter()
    for path in folders:
        with patch.object(timing,"FingerprintReads",prior.FingerprintReads),patch.object(timing,"render_fingerprints",prior.render_fingerprints):
            before=timing.load(path)
            text=timing.render(before)
        after=timing.load(path)
        assert before==after and text==timing.render(after)
        fp=after["fingerprint_reads"] or {}
        counts.update({k:fp.get(k,0) for k in ("stored","inline","unmeasured","invalid","n")})
        print(path.name,after["tests"],fp.get("complete"),flush=True)
    print(dict(counts))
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
from testence.assurance import ui_steps,attempt_scope,_scope_error
from testence.engine._fingerprint import valid_field_fingerprint
from collections import Counter,defaultdict
overall=Counter()
per_kind=defaultdict(Counter)
for label in "y z aa ab ac ad".split():
    name="s8295-ch"+label
    run=name+"-pairedcss"
    clock=json.loads((z/name/run/"step-clock.json").read_text())
    with (suite/"runs"/run/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    proofs=defaultdict(list)
    for e in events:
        if e.get("proof_id"):proofs[e["proof_id"]].append(e)
    steps={proof:ui_steps(rows) for proof,rows in proofs.items()}
    bound={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="assertion" and e.get("step") and e.get("oracle_kind")=="ui"}
    local=Counter()
    for e,r in zip(ends,clock):
        if (e.get("operation") or {}).get("method")!="expect_value":continue
        obs=bound[e["proof_id"],e["step"]]
        start=steps[e["proof_id"]][obs["assertion_id"]]
        assert start["step"]==e["step"] and obs["outcome"]=="passed" and obs["actual"]["visible"] is True
        assert e["status"]=="ok" and e["children"]==0 and e["fingerprint"]["text"]==""
        assert valid_field_fingerprint(e["fingerprint"])
        assert _scope_error(start) is None and attempt_scope(start)==attempt_scope(e)
        assert e["operation"]["producer"]=="testence.dsl.steps.Actions.expect_value"
        assert start["operation"]==dict(e["operation"],dispatch="not_called")
        local["valid"]+=1
        local["sources"]+="fingerprint_source" in e
    print(label,dict(local))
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
from testence.assurance import ui_steps
from collections import Counter,defaultdict
overall=Counter()
per_kind=defaultdict(Counter)
for label in "y z aa ab ac ad".split():
    name="s8295-ch"+label
    run=name+"-pairedcss"
    clock=json.loads((z/name/run/"step-clock.json").read_text())
    with (suite/"runs"/run/"run.jsonl").open("rb") as stream:
        events=list(map(json.loads,stream))
    ends=[e for e in events if e["kind"]=="step.end"]
    assert len(ends)==len(clock)==2450 and [e["seq"] for e in ends]==[r[0] for r in clock]
    proofs=defaultdict(list)
    for e in events:
        if e.get("proof_id"):proofs[e["proof_id"]].append(e)
    steps={proof:ui_steps(rows) for proof,rows in proofs.items()}
    bound={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="assertion" and e.get("step") and e.get("oracle_kind")=="ui"}
    local=Counter()
    for e,r in zip(ends,clock):
        if (e.get("operation") or {}).get("method") not in ("expect_enabled","expect_disabled"):continue
        obs=bound[e["proof_id"],e["step"]]
        start=steps[e["proof_id"]][obs["assertion_id"]]
        assert start["step"]==e["step"] and obs["outcome"]=="passed"
        assert e["status"]=="ok" and e["children"]==0
        row=Counter(steps=1,ms=e["duration_ms"])
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row["errors"]+=error
        per_kind[(e["operation"]["method"],(e.get("fingerprint") or {}).get("tag"),start["target"].split("=")[0][:14])].update(row)
        local.update(row)
    print(label,local["steps"])
    overall.update(local)
print("totals",{k:round(v,3) for k,v in overall.items()})
for k,c in per_kind.items(): print(k,{a:round(b,3) for a,b in c.items()})
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/_fingerprint.py","src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","tests/test_field_sample.py","src/testence/timing_fingerprints.py","bench/field_sample.py","tests/test_field_timing.py")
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
for f in ["src/testence/engine/_fingerprint.py","src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","tests/test_field_sample.py","src/testence/timing_fingerprints.py","bench/field_sample.py","tests/test_field_timing.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
import subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine.playwright_cdp import PlaywrightCdpEngine as E
for script in (E._VISIBLE_VALUE,E._VISIBLE_VALUE_SAMPLE):
    assert "__CHECK__" not in script and "__FINGERPRINT__" not in script
    subprocess.run(["node","--check"],input=f"({script})".encode(),check=True)
    print(len(script.encode()))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

Pending serial proof from the worktree root.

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
$lab="$z/s446-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_field_timing.py tests/test_timing_fingerprints.py tests/test_field_sample.py tests/test_ui_values.py tests/test_private_fingerprints.py tests/test_fingerprint_diagnostics.py tests/test_fingerprint_reuse.py tests/test_state_budget.py tests/test_step_operation.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'bound field sample'}
    & $tv -B bench/field_sample.py > "$lab/fields.json" 2> "$lab/fields.err"
    if($LASTEXITCODE){throw 'field cost'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
