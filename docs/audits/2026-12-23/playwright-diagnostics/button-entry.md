# S8-530 · Include first visibility in the button experiment

28 December 2026 on Windows 11, CPython 3.13.11, Playwright Python 1.62.0.
Testence `codex/outcome-scopes`, parent `77c5cff7910e0d4fc78d6450abf65cf89270c4d5`.
Synthetic NextDish `135437be8b459b826ef19cc776fbc177b5686580`. Lab only.
Production dispatch, UI evidence, the reviewed plans, CI and release stay unchanged.

## Pick the call before estimating the savings

Per archive medians across six existing NextDish banquet runs y through ad,
each with 24 tests. Engine totals include all recorded outcomes and waiting.
Do not add them to inclusive step time or interpret them as protocol latency.

| Operation | Calls per run | Median total ms |
|---|---:|---:|
| click | 618 | 27,396.2 |
| expect_visible | 108 | 25,826.5 |
| observe_together | 2 | 20,007.1 |
| expect_text | 478 | 9,241.7 |
| fill | 331 | 3,577.4 |
| expect_hidden | 50 | 3,433.3 |
| expect_enabled | 41 | 1,813.9 |
| expect_disabled | 17 | 43.9 |

The two grouped checks cost more than all text checks together. Keep their
original failure budgets. Do not remove actionability from clicks. Inspect
adjacent reads instead. A separate coverage gap surfaced in the archives.
In every run 164 successful [value selections](select-value.md) have no
`select` entry in test.waits. All 23 label selections do have a corresponding
count. The historical method at eac0612 lacked the timer. The current method
already has one. Equal summaries can both omit the same work. Investigate
a per-attempt lower bound for known dispatches without attributing wrapper
calls or skipped work to an operation.

## Eligible shape

Join the [previous study](button-sample.md) by proof, step and sequence.
Of 180 successful bound state assertions, 54 have input fingerprints and
126 have button fingerprints. For 114 buttons, 102 by role and 12 by CSS,
the saved clock has one wait_for, one other, one is_visible, one writer and
one input_value with no errors and no wait_for_timeout. The other 12
buttons needed pauses. The historical other bucket cannot identify the
protocol command. The sample identifies a workload for a controlled trial.

| 114 steps across six archives | Sum ms |
|---|---:|
| Total inclusive | 1,730.8 |
| Initial wait_for | 614.984 |
| Other | 308.987 |
| Final is_visible | 305.513 |
| Diagnostic input_value | 345.933 |
| Writer | 50.444 |

The two visibility calls cost 920.497 ms across the six archives. The
combined candidate must still perform both visibility checks. No measured
savings, live run or extrapolation to 1,000 tests. Latest evidence remains
`s8295-chad-pairedcss`, including CORE-447 s58 and CORE-446 s67.
Unchanged violations CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

## Experiment and limits

[--full in the button lab](../../../../bench/button_sample.py) adds initial
visibility to both arms. Expected command audit for a ready native button
on the main page, without tracing or frames, with Playwright 1.62.0.

* Separate uses waitForSelector, isEnabled or isDisabled, isVisible and a
  fresh inputValue or evaluateExpression. The simple CSS fixture uses a
  different diagnostic path from the archive.
* Combined uses isEnabled or isDisabled on a selector that resets a guard
  on every resolution, rejects a second original match before filtering,
  checks native visibility and marks the node in an isolated WeakMap.
  A second inputValue independently confirms uniqueness, visibility, node
  identity and the desired state, and returns a fresh diagnostic. Two
  hidden CSS matches must fail. The role locator retains native rules.

Full mode applies one 1,000 ms host deadline to both arms, including the
last receipt. The combined final query is capped at 500 ms or remaining
time. The baseline still uses the normal diagnostic timer and rejects
late delivery on return. The original state-only experiment remains
available without the flag. This stricter lab deadline and rejection of
replacements are experimental. A slow diagnostic can invalidate a lab
sample. No change to product verdicts until the diagnostic failure policy,
identity across rerenders and results under load are resolved. Neither
arm observes every intermediate reversal.

## Reproduction and next proof

[Button controls](../../../../tests/test_button_sample.py) grew from 45
to 96 cases by AST count. They cover disabled fieldsets, legends, ARIA
inheritance, open shadow DOM, hidden duplicates before and between polls,
navigation, changed nodes, deadlines and channel calls. Ruff passed on
610 files and mypy on 163 source files plus both changed files. Python
3.10 syntax and Node syntax passed for the substituted 3,527-byte selector.
Host policy precludes background pytest and Chromium. Run from the worktree.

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
from testence.evidence import reader
from collections import Counter
import statistics
docs=[]
for root in groups[1]:
    n,ms=Counter(),Counter()
    for e in reader.read_run_ledgers(root):
        if e['kind']=='test.waits':
            for op,g in e['by_op'].items():
                n[op]+=g['n']
                ms[op]+=g['ms']
    docs.append((n,ms))
for op in ('click','expect_visible','observe_together','expect_text','fill','expect_hidden','expect_enabled','expect_disabled','select','select_label','select_value'):
    print(op,sorted({d[0][op] for d in docs}),round(statistics.median(d[1][op] for d in docs),1))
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
from testence.evidence import reader
from collections import Counter
for root in groups[1]:
    edges=Counter()
    count=Counter()
    for e in reader.read_run_ledgers(root):
        if e['kind']=='test.waits':count.update({k:v['n'] for k,v in e["by_op"].items()})
        if e['kind']=='step.end' and (op:=e.get("operation",{})).get("method")=="select":
            edges[(op.get("by"),op.get("dispatch"),e.get("status"))]+=1
    print(root.name,edges.most_common(3),sorted((k,n) for k,n in count.items() if "select" in k or k=="other"))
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
from testence.assurance import ui_steps
from collections import Counter,defaultdict
overall=Counter()
patterns=Counter()
direct=Counter()
locators=Counter()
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
        if tag=="button":
            shape=tuple((key,n) for key,(n,elapsed,error) in r[-1].items())
            patterns[shape]+=1
            if row["errors"]==0 and set(r[-1])=={"wait_for","other","is_visible","writer","input_value"} and all(row[k]==1 for k in ("wait_for","other","is_visible","input_value")):
                direct.update(row)
                locators[start["target"].split("=")[0]]+=1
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
print(patterns,direct,locators)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
git show eac0612:src/testence/engine/playwright_cdp.py|Select-String 'def select\(' -Context 0,10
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

On an authorized interactive host, run serially and inspect `full-buttons.json`
under `outputs/s8155-20261221/s530-<id>`. Verify four versus two commands
for ready buttons, exact fingerprints, both states, both locator types,
zero and 250 siblings. Inspect the 16 paired blocks in both orders. Reject
lost strict errors, false success, stale identity or reproducible tail
regressions. Keep small repeatable wins. No CI changes.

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
$lab="$z/s530-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_button_sample.py tests/test_enabled_wait_budget.py tests/test_ui_assertions.py tests/test_outcome_snapshot.py tests/test_fingerprint_reuse.py tests/test_state_budget.py --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'button controls'}
    & $tv -B bench/button_sample.py > "$lab/buttons.json" 2> "$lab/buttons.err"
    if($LASTEXITCODE){throw 'button cost'}
    & $tv -B bench/button_sample.py --full > "$lab/full-buttons.json" 2> "$lab/full-buttons.err"
    if($LASTEXITCODE){throw 'button entry'}
    & $tv -B -u bench/spa_latency.py *> "$lab/spa.log"
    if($LASTEXITCODE){throw 'SPA gate'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
