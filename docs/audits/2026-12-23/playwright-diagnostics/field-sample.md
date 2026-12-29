# S8-445 · Observe a field and its diagnostic together

27 December 2026 on Windows 11 with Python 3.13.11. Testence
`codex/outcome-scopes` after `d8f7b33`. Synthetic NextDish checkout
`135437be8b459b826ef19cc776fbc177b5686580`. No new run, browser,
change to application, CI, test plans, expected values, proof IDs
or timeouts.

## Opportunity in existing evidence

Used the [six paired CSS archives](private-fingerprints.md) and aligned
all 2,450 step ends per run with the recorded Playwright clocks by seq.
Matched each successful bound expect_value to a UI assertion on the same
proof and step. All 612 fields had a private fingerprint with empty text.
588 inputs and 24 textareas participated. No select sample in these runs.

| Run suffix | Steps | Total step ms | Checks including polls | Diagnostic input_value ms |
| --- | ---: | ---: | ---: | ---: |
| y | 102 | 1690.3 | 128 | 322.556 |
| z | 102 | 1848.2 | 131 | 309.092 |
| aa | 102 | 1602.8 | 126 | 310.076 |
| ab | 102 | 1626.9 | 127 | 304.247 |
| ac | 102 | 1690.8 | 129 | 312.026 |
| ad | 102 | 1648.5 | 128 | 311.243 |

Of 10,107.5 ms, 769 evaluate_all calls took 3,729.048 ms, 157 pauses
took 3,745.261 ms and 612 separate diagnostic calls took 1,869.241 ms
(18.49% of these steps). See [transport attribution](input-budget.md).
Every wait and value comparison is still required. One fewer call per
successful check is the hypothesis. Combined script length increases
from 1,616 to 4,000 UTF-8 bytes per poll before protocol encoding. The
new code still collects and transports metadata. This is not a measured
speedup and is not an estimate for a full suite.

Last source `s8295-chad-pairedcss`. Twenty verified and four violated
cases. First failures at CORE-455 s131, CORE-463 s45, CORE-458 s82 and
CORE-464 s142. The field checks do not correct those failures.

## Implementation and limits

* The [DSL](../../../../src/testence/dsl/steps.py) opens a
  [per-call destination](../../../../src/testence/engine/_fingerprint.py)
  only around bound expect_value with every-green. Reset in finally.
  Only the same engine and target can supply a result. The ordinary
  path remains for third-party adapters, custom fingerprint hooks,
  tracing, unbound checks, direct engine calls and once mode.
* [Playwright](../../../../src/testence/engine/playwright_cdp.py)
  executes the original exact visible field comparison on each poll.
  Only a successful comparison reads attributes on that node before
  yielding. Use prototype accessors and the shared fingerprint function
  without reading textContent. No field value or label text is added
  to the reply. Existing selectors and element attributes can still
  contain sensitive data. This evaluation runs in the page world and
  does not defend against a page replacing prototype implementations.
* The same deadline includes delivery of the reply. An unexpected reply
  envelope is inconclusive. A missing, malformed or failed diagnostic
  is reported separately after a valid confirmation. Never read a second
  element to repair the diagnostic. No fingerprint_read_us is invented.
  [English](../../../en/evidence-schema.md) and
  [Russian](../../../ru/evidence-schema.md) contracts updated.

## Proving the change

Ruff checked formatting and lint on 530 files. Mypy passed on src/scripts
(157 files) and the five changed Python files. Python 3.10 syntax, Node
syntax for both scripts and diff checks passed. The [27 new controls](../../../../tests/test_field_sample.py)
and [paired study](../../../../bench/field_sample.py) are pending on an
authorized host. No live speed or regression claim yet.

For each of CSS, named role, textarea, select and frame, require two
commands in the separate arm and one in the combined arm on a ready
field. Validate full fingerprint equality, no leaked value, bound UI
proof, wait ledger and independent calls. The separate arm uses once
without a store, forcing a fresh read every time. Command inspection
is outside wall timing. Alternate ABBA and BAAB for 16 blocks per case.
Report median, p95 and paired delta. Investigate any regression, especially
when repeated polls dominate. Reject a changed verdict, missed duplicate,
hidden or late success, different diagnostic on a stable field or
disclosure. A field replaced after observation must retain the original
fingerprint. Rerun a NextDish comparison on the stand before extrapolation.

Read-only archive analysis and static checks from the worktree root.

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
        if (e.get("operation") or {}).get("method")!="expect_value":continue
        obs=bound[e["proof_id"],e["step"]]
        start=steps[e["proof_id"]][obs["assertion_id"]]
        assert start["step"]==e["step"] and obs["outcome"]=="passed" and obs["actual"]["visible"] is True
        assert e["status"]=="ok" and e["children"]==0 and e["fingerprint"]["text"]==""
        row=Counter(steps=1,ms=e["duration_ms"])
        for key,(n,elapsed,error) in r[-1].items():
            row[key]+=n
            row[key+"_ms"]+=elapsed/1e6
            row["errors"]+=error
        per_kind[e["fingerprint"]["tag"]].update(row)
        local.update(row)
    print(label,{k:round(v,3) for k,v in local.items()})
    overall.update(local)
print("totals",{k:round(v,3) for k,v in overall.items()})
for k,c in per_kind.items(): print(k,{a:round(b,3) for a,b in c.items()})
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/_fingerprint.py","src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","bench/field_sample.py","tests/test_field_sample.py")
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
for f in ["src/testence/engine/_fingerprint.py","src/testence/engine/playwright_cdp.py","src/testence/dsl/steps.py","bench/field_sample.py","tests/test_field_sample.py"]:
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

Pending serial proof. Artifacts under the new directory in this command.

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
$lab="$z/s445-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_field_sample.py tests/test_ui_values.py tests/test_private_fingerprints.py tests/test_fingerprint_diagnostics.py tests/test_fingerprint_reuse.py tests/test_state_budget.py tests/test_step_operation.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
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
