# S8-489 · One rounded sum while outcomes agree

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `128b4c3fba674f282919ab0721f44af53148403a`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No browser, schedule, timeout, claim, CI or release changes.

## Cost of recording the waits

[The summary writer](../../../../src/testence/timing_waits.py) builds
an operation row and a partition by engine outcome. As long as that
operation has only one outcome, both sums have seen the same ordered
entries. Compute the rounded sum once and give both independent rows
the same numbers. From the first different outcome onwards, accumulate
both separately, preserving each step of the old rounding. Grouped UI
conditions still have their own counters.

Out of 10,008 calls in two four-worker archives, 9,992 belonged to
single-outcome operations within an attempt. All 11,664 calls in six
NextDish archives belonged to such groups. The stored lists retain
only five calls per attempt. Restored the two-number confirmation tuple
before projection, since the wire representation is a JSON list.
Direct use of that list would omit the optional deadline fields.

Compared all 2,144 saved lists with the previous function, including
types and serialized key order. All 10,720 entries agreed, including
16 entries in mixed outcome groups. On the 1,992 lists that contained
every call the result also matched the original by_op, ignoring order
of keys since top is in duration order. The other 152 lists cannot
establish whole-attempt equality. No missing calls were filled in.

Four warm pairs and 20 alternating pairs per row. Median elapsed ms for
constructing the summaries in memory from the saved duration order.

| Sample | Lists | Calls | Parent ms | New ms | Reduction | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scale, all saved lists | 2,000 | 10,000 | 48.5973 | 37.9694 | 21.87% | 19 |
| Scale, complete lists only | 1,992 | 9,960 | 48.6167 | 39.7773 | 18.18% | 19 |
| NextDish, top five only | 144 | 720 | 3.1654 | 2.7805 | 12.16% | 15 |
| NextDish, same entries concatenated per archive | 6 | 720 | 3.1911 | 2.4952 | 21.80% | 19 |

The last row measures longer input lists only. It merges independent
attempts and cannot stand in for their actual summaries. The complete
scale lists saved about 4.4 ms per thousand in this process. No elapsed
suite gain measured. Scale runs `r-20261225-202752-a55b62` and
`r-20261225-202943-b3043e` were read from the paths below.

## What accounts for dashboard visibility time?

Across [the six archived runs](poll_context.py), each login step s6
had one unique matching address within the proof and one saved engine
entry. Validate the entire step sequence and match by proof, target
and step clock sequence. Include all 144 logins even where later
checks failed. Compare three overlapping timers. The confirmation
interval is the original budget minus its recorded remainder.

| wait_for calls per login | Steps | Sum of native calls ms | Engine minus native ms | Confirmation minus native ms |
| --- | ---: | ---: | ---: | ---: |
| 2 | 26 | 5,189.7553 | 2.0447 | 1.8167 |
| 3 | 118 | 27,875.1845 | 11.5155 | 10.7025 |

Only 13.5602 ms of 33,078.5 ms fall outside the native calls inside
the engine wait. Individual engine times are rounded to 0.1 ms.
The native calls include app readiness, driver polling and transport.
The [DOM experiment](dashboard-return.md) is still needed. The
older ledgers lack per-call visibility probes. Cross-check those
against the experimental clock when present in future runs and keep
fast calls outside the top five in the denominator.

Ruff passed on 577 files. Mypy passed on 162 source files and two
changed files after annotating the heterogeneous ledger. AST counted
[29 new cases](../../../../tests/test_wait_summary.py). Pytest, synthetic
controls and Chromium remain pending under the primary laptop background
policy. Last archived run `s8295-chad-pairedcss` has 20 verified cases
and violations at CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464
s142. See [the ranking](slowest-waits.md) for individual coordinates.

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
from testence import metrics
from testence.timing_waits import summarize_operations
from collections import Counter
import itertools
def normalize(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True)
def load_events(paths):
    return [e for path in paths for e in metrics.read_raw_run(path) if e["kind"]=="test.waits"]
from statistics import median
from time import perf_counter_ns
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
parent=prior("timing_waits","128b4c3fba674f282919ab0721f44af53148403a").summarize_operations
def restore(entry):
    row=entry.copy()
    if "confirmation" in row:
        assert type(row["confirmation"]) is list and len(row["confirmation"])==2
        row["confirmation"]=tuple(row["confirmation"])
    return row
def paired(ledgers):
    def elapsed(fn):
        t=perf_counter_ns()
        for ledger in ledgers:
            fn(ledger)
        return (perf_counter_ns()-t)/1e6
    functions=(parent,summarize_operations)
    runs=[]
    for i in range(24):
        pair=[0.0,0.0]
        for j in (i%2,1-i%2):pair[j]=elapsed(functions[j])
        if i>=4:runs.append(pair)
    old,new=map(median,zip(*runs))
    print(len(ledgers),sum(map(len,ledgers)),round(old,4),round(new,4),round(100*(1-new/old),2),sum(b<a for a,b in runs),flush=True)
for paths in groups:
    events=load_events(paths)
    counts=Counter()
    ledgers=[]
    for e in events:
        ledger=list(map(restore,e["top"]))
        before=parent(ledger)
        after=summarize_operations(ledger)
        compare(before,after,"by_op")
        assert json.dumps(before,allow_nan=False)==json.dumps(after,allow_nan=False)
        if e["ops"]==len(ledger):
            assert normalize(after)==normalize(e["by_op"])
            counts["complete"]+=1
        for op,group in e["by_op"].items():
            counts["mixed" if len(group["outcomes"])>1 else "single"]+=group["n"]
            counts["groups"]+=1
        for op,part in after.items():
            counts["observed_mixed" if len(part["outcomes"])>1 else "observed_single"]+=part["n"]
        ledgers.append(ledger)
    print(counts)
    paired(ledgers)
    if not counts["complete"]:
        paired([list(itertools.chain.from_iterable(ledgers[j:j+24])) for j in range(0,len(ledgers),24)])
    else:paired([row for e,row in zip(events,ledgers) if e["ops"]==len(row)])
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
from testence import metrics
from poll_context import read_steps
from statistics import median
from collections import Counter
cases=[]
for path in groups[1]:
    events=metrics.read_raw_run(path)
    clocks=json.loads((z/path.name.removesuffix("-pairedcss")/path.name/"step-clock.json").read_text())
    read_steps(events,clocks,path.name,require_totals=True)
    by_seq={seq:(own,ops) for seq,total,own,ops in clocks}
    waits={e["proof_id"]:e for e in events if e["kind"]=="test.waits"}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    login=[e for e in events if e["kind"]=="step.end" and e["step"]=="s6"]
    assert len(login)==len(waits)==24
    for end in login:
        assert end["status"]=="ok" and not end["children"]
        start=starts[end["proof_id"],"s6"]
        assert start["intent"]=="expect "+start["target"]+" visible"
        own,ops=by_seq[end["seq"]]
        n,ns,failed=ops["wait_for"]
        assert n==1+failed
        wait=waits[end["proof_id"]]
        peaks=[r for r in wait["top"] if r["op"]=="expect_visible" and r["detail"]==start["target"]]
        assert len(peaks)==1 and peaks[0]["ok"] is True
        assert sum(1 for (proof,s),a in starts.items() if proof==end["proof_id"] and a.get("target")==start["target"])==1
        candidate=peaks[0] if peaks else {}
        confirmation=candidate.get("confirmation")
        elapsed=confirmation[0]-confirmation[1]/1000 if confirmation else None
        assert abs(elapsed-candidate["ms"])<=0.1 and elapsed>=ns/1e6
        cases.append((n,ns/1e6,candidate.get("ms"),elapsed,own/1e6))
print(len(cases),Counter((n,m is not None,c is not None) for n,t,m,c,h in cases))
for n in sorted(set(r[0] for r in cases)):
    sub=[r for r in cases if r[0]==n]
    print(n,len(sub))
    for label,values in (("native",[t for _,t,m,c,h in sub]),("host-native",[h-t for _,t,m,c,h in sub]),("engine-native",[m-t for _,t,m,c,h in sub if m is not None]),("confirm-native",[c-t for _,t,m,c,h in sub if c is not None])):
        if values:print(label,len(values),*(round(f(values),4) for f in (min,median,max,sum)))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_wait_summary.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing_waits.py","tests/test_wait_summary.py")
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
$lab="$z/s489-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
