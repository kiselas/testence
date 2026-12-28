# S8-509 · Confirm readiness before returning a value

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence branch `codex/outcome-scopes`, parent
`a64008f851e269283f02dedb9ef4798ca4c2f367`. Synthetic Chromium Headless
Shell evidence from [two four-worker runs](scale.md) and
[six NextDish runs](step-sources.md) at NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. No product, plan, CI or release change.

## Contract and cost

The installed driver bundle SHA-256 was
`3258D1CF334C6AFC95F22AA9C292436CB976B391E0437F1359C83B84F0CB9D66`.
Its inputValue at line 23632 resolves the control, follows labels and reads
the value in the browser. The [engine](../../../../src/testence/engine/playwright_cdp.py)
now uses that strict read directly. Only explicit nth selects a position.

| Path | Parent Playwright calls | Candidate calls | Required observation |
| --- | ---: | ---: | --- |
| Populated input | 2 | 1 | Return that non-empty value, including whitespace |
| Empty input then hydration | 2 | 3 | Wait, then read the current control with the remainder |
| View | 2 | 2 | All checks in one sample, accept by reply time, dispose even on a late reply |
| List content | 2 | 2 | Wait for visibility, then reject a count below the requested floor |

Call counts describe successful Python paths. Driver retries and elapsed time
remain unmeasured. An initially empty field costs an extra read. No observed
frequency supports a net speed claim. List visibility and count still use two
samples. A replacement with enough text rows can pass. Use a simultaneous
view for a joint condition. Playwright count has no timeout argument, so
a blocked call can exceed the limit. The result is rejected on return.
The [timing reader](../../../../src/testence/timing_deadlines.py) now
recognizes all three confirmations and [profiling](../../../../src/testence/profiling.py)
names the previously unrecorded content wait. No value enters the new counters.

## Saved evidence and priority

Compared parent and candidate wait summaries for each event including types,
outcomes and deadline fields. All 2,439 comparisons agreed, covering 22,821
recorded operations. None included the three changed names. In particular
the older engine had no separate content counter. This checks compatibility
of old reports only. It cannot exercise the new branches.

| Input | Folders | Raw events | Wait summaries | Operations |
| --- | ---: | ---: | ---: | ---: |
| Scale | 2 | 54,094 | 2,000 | 10,008 |
| NextDish | 6 | 42,894 | 144 | 11,664 |
| Other saved controls | 173 | 10,777 | 295 | 1,149 |

In the six NextDish runs 3,708 successful clicks took 164,565.8 ms.
Of 155,412.7 ms in 648 successful visibility checks, 111,904.0 ms were
in CORE-443. Retain the [two presence checks](presence.md) and their
timeouts. All 12 grouped reads returned normally in 120,049.6 ms with
[condition mismatches](slowest-waits.md). They remain failures at the step
level. These totals overlap step time. Next prioritize [S8-508](seek-pairs.md)
and compare complete paths in both orders, including driver CPU and p95.
In the scale pair, 3,992 successful text checks took 57,654.1 ms and
eight failures took 12,053.8 ms. Keep their timings separate.

Latest NextDish input `s8295-chad-pairedcss` retains CORE-455 s131,
CORE-463 s45, CORE-458 s82 and CORE-464 s142. The last older full run
`r-20261226-192432-415196` is documented in [S8-364](reader-schedule.md).
No new run ID. Ruff format and lint passed across 592 files, mypy passed
162 source files and four changed files after adding a list annotation.
The [regression module](../../../../tests/test_field_deadlines.py) contains
22 cases by static expansion, including four browser cases. No new pytest,
Chromium or latency run on the primary laptop. No independent review.

## Reproduce the offline comparison and static checks

Run from the Testence worktree. Input folders below are read only.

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
Get-FileHash .venv/Lib/site-packages/playwright/driver/package/lib/coreBundle.js
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from collections import Counter
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]


paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85
base=z/'pytest-full365'
roots=sorted({f.parent for f in base.rglob("run-gw*.jsonl") if not any(s.endswith("current") for s in f.parts)})
from testence.evidence import reader
all_roots=list(dict.fromkeys(paths+legacy+roots))
print("folders",len(all_roots))
from testence import timing_waits as current
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
rev="a64008f851e269283f02dedb9ef4798ca4c2f367"
old=prior("timing_waits",rev)
old.timing_deadlines=prior("timing_deadlines",rev)
old.OPERATIONS=(old.OPERATIONS-set(current.OP_HINTS))|set(prior("profiling",rev).OP_HINTS)
def summary(module,event):
    waits=module.WaitOutcomes()
    waits.observe(event)
    return module.wait_row([waits],complete=True)
for name,archive in zip(("scale","NextDish","other"),[*groups,all_roots[8:]]):
    ops,ms,parts,samples=Counter(),Counter(),Counter(),Counter()
    waits=events=0
    for root in archive:
        rows=reader.read_run_ledgers(root)
        events+=len(rows)
        for row in rows:
            if row.get("kind")=="test.waits" and "by_op" in row:
                waits+=1
                compare(summary(old,row),summary(current,row),"wait summary")
                for op,entry in row["by_op"].items():
                    ops[op]+=entry["n"]
                    ms[op]+=entry["ms"]
                    for outcome,data in entry.get("outcomes",{"unknown":entry}).items():
                        parts[op,outcome]+=data["ms"]
                        samples[op,outcome]+=data["n"]
    print(name,len(archive),events,waits,sum(ops.values()),{k:ops[k] for k in ("wait_for_value","wait_for_view","wait_for_content","expect_value","expect_text","click")})
    print([(op,ops[op],round(cost,1)) for op,cost in ms.most_common(5)])
    if name!="other":
        print([(op,key,samples[op,key],round(cost,1)) for (op,key),cost in parts.most_common(12)])
visibility=Counter()
for root in groups[1]:
    for row in reader.read_run_ledgers(root):
        if row.get("kind")=="test.waits":
            group=row["by_op"].get("expect_visible")
            if group:
                visibility[row["case_id"]]+=group["ms"]
print(round(visibility["banquets.ru.core-443"],1),round(sum(visibility.values()),1))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_field_deadlines.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/engine/playwright_cdp.py","src/testence/profiling.py","src/testence/timing_deadlines.py","tests/test_field_deadlines.py")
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

## Next serial proof on the test host

Keep D-40 and D-44 failing the view and preserve the independent React oracle.
Collect the control, full and example logs and the paired view JSON under
the new lab directory. Compare populated and empty fields separately on the
same host before attributing any suite time to the reduced read count.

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
$lab="$z/s509-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q tests/test_field_deadlines.py tests/test_state_deadline.py tests/test_wait_deadlines.py tests/test_reactive_view.py tests/test_box_collection.py tests/test_list_sample.py tests/test_release_corpus.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'readiness controls'}
    & $tv -B -m bench.react_view_latency --pairs 12 --output "$lab/view.json" *> "$lab/view.log"
    if($LASTEXITCODE){throw 'react view'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
