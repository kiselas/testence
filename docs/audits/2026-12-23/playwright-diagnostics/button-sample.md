# S8-447 · Can a state check and its final button sample use two commands?

27 December 2026, Windows 11, Python 3.13.11, Playwright Python 1.62.0.
Testence `codex/outcome-scopes` against `8dde7db`, synthetic NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Lab only. No production,
NextDish or CI changes. No new run or measured speedup.

## Which checks would benefit?

Matched assertion and clock rows by proof, step and sequence in the six
[paired CSS archives](field-timing.md). Each has 2,450 step ends and 30
bound, passing state checks. Grouped by saved tag and locator kind.
Times in milliseconds across all six runs, including repeated cases.

| Element and locator | Steps | Step total | Final is_visible | Diagnostic input_value |
| --- | ---: | ---: | ---: | ---: |
| button by role | 114 | 2,343.0 | 306.512 | 347.293 |
| button by CSS | 12 | 184.6 | 32.436 | 36.530 |
| input by CSS | 54 | 1,320.6 | 123.855 | 144.362 |

The two final calls on buttons took 722.771 ms combined. This is the
cost to beat. The next query still has to resolve the locator, determine
visibility and collect attributes. The tag alone cannot prove eligibility.
Last archive `s8295-chad-pairedcss` includes CORE-447 s58 and CORE-446
s67 for buttons and CORE-447 s52 for an input. Existing violations
remain CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Why keep the check in the lab?

In the installed driver, `isVisibleInternal` observes a strict match
immediately. `inputValue` uses `_waitForFunctionOnSelector`, which can
resolve again across a document change. A visible replacement might
have the opposite state. Driver file
`.venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js`
SHA-256 `3258d1cf334c6afc95f22aa9c292436cb976b391e0437f1359c83b84f0cb9d66`.

The [prototype](../../../../bench/button_sample.py) times the state
read through the final diagnostic. Both arms share the existing strict
state waiter. Initial visibility is exercised outside the timed interval
in the positive [controls](../../../../tests/test_button_sample.py).
The candidate tags the original node in an isolated WeakMap during the
state query. One synchronous selector then checks original multiplicity,
Playwright visibility, node identity and the requested native disabled
state before returning the diagnostic. A detached input carries the
result even on absence. No second diagnostic lookup or application
attribute. A hidden CSS duplicate must fail. A role query retains its
own native rules for excluding hidden elements.

These are two observations. A temporary reversal between them can
still escape detection. Replacement during a legitimate re-render can
also make a stricter check fail. The experiment rejects unsupported
controls and diagnostic errors. Production needs a separate diagnostic
error path, a decision about identity across re-renders and coverage
for the full DSL, traces, frames, navigation during dispatch and time
budgets. Keep the existing engine until these issues are resolved.

## Verification and adoption

Ruff checked formatting and lint on 533 files. Mypy checked 157 source
files and both changed files. The latter used explicit package bases
for the bench namespace. Python 3.10 syntax, generated JavaScript
syntax and diff checks passed. The 45 parametrized cases counted by
AST, Chromium experiment and full suite await an authorized host.
Archive totals went to the console. Run from the worktree root.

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
        tag=e["fingerprint"]["tag"]
        kind=start["target"].split("=")[0]
        if label=="ad" and (tag,kind) not in local:
            print(e.get("case_id"),e["step"],tag,kind)
        local[tag,kind]+=1
        per_kind[tag,kind].update(row)
        local.update(row)
    print(label,local["steps"])
    overall.update(local)
print("totals",{k:round(v,3) for k,v in overall.items()})
for k,c in per_kind.items(): print(k,{a:round(b,3) for a,b in c.items() if a in ("steps","ms","input_value_ms","is_visible_ms")})
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("bench/button_sample.py","tests/test_button_sample.py")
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
& .venv/Scripts/mypy.exe --cache-dir "$z/mypy381-fc898120cdaf4547a9f8fc8e71d0fa15" --follow-imports=silent --explicit-package-bases --check-untyped-defs @files
if($LASTEXITCODE){throw 'mypy changed'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
for f in ["bench/button_sample.py","tests/test_button_sample.py"]:
    source=ast.parse(Path(f).read_text(encoding="utf-8"),feature_version=(3,10))
counts=[math.prod(len(d.args[1].elts) for d in s.decorator_list if isinstance(d,ast.Call)
              and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize")
        for s in source.body if isinstance(s,ast.FunctionDef) and s.name.startswith("test_")]
print(counts,sum(counts))
import subprocess
sys.path.insert(0,str(Path("src").resolve()))
from bench.button_sample import SELECTOR
assert "__FINGERPRINT__" not in SELECTOR
subprocess.run(["node","--check"],input=f"({SELECTOR})".encode(),check=True)
print(len(SELECTOR.encode()))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
```

On an authorized host, run the following serially. Check the command
audit for three versus two calls on immediate successes. Compare the
16 paired ABBA/BAAB blocks for both states, CSS and role, with zero
and 250 sibling buttons. Preserve smaller wins if repeatable. Reject
any false success, lost strict error, fingerprint drift or consistent
p95 regression. Inspect raw samples in `buttons.json` before proposing
a production change. The CSS fixture uses a simple ID and therefore a
different baseline diagnostic command from the archived CSS locators.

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
$lab="$z/s447-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_button_sample.py tests/test_enabled_wait_budget.py tests/test_ui_assertions.py tests/test_outcome_snapshot.py tests/test_fingerprint_reuse.py tests/test_state_budget.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'button controls'}
    & $tv -B bench/button_sample.py > "$lab/buttons.json" 2> "$lab/buttons.err"
    if($LASTEXITCODE){throw 'button cost'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
