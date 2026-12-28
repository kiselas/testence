# S8-488 · Find slow individual engine calls in saved ledgers

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `987f9bc7adab968444a3fead4cb6a275284c0c5b`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the producer, browser operations, UI plan, assertions, CI or release.

## What took time

The [six saved NextDish runs](poll_context.py) have 120 passing attempts.
Their 558 successful top-level `expect_visible` calls total 147,698.0 ms.
Match the step clocks by sequence within each archive and reconcile
the counts by proof. The 12 presence checks in CORE-443 s48 and s52
alone consumed 109,735.0 ms (74.30%). All visibility checks in that case
took 111,904.0 ms. Only the two indicated checks per run have been
matched individually here by operation and unique target in the saved
list. No target is copied into the report.

| Passing steps | Steps | Native wait_for calls | Total host ms | Median per step ms |
| --- | ---: | ---: | ---: | ---: |
| Bound visibility outside the two presence steps | 192 | 192 | 4,839.367 | 7.622 |
| Login s6 | 120 | 342 | 27,632.875 | 229.814 |
| Presence s48 and s52 | 12 | 150 | 109,731.611 | 9,184.073 |
| Visibility before enabled or disabled | 168 | 168 | 882.344 | 4.955 |
| Other unbound visibility | 66 | 73 | 4,575.334 | 61.930 |

The host measurements in `step-clock.json` overlap the engine totals.
They omit wrapper work. They do not measure DOM readiness or identify
the cause of each exception. The 168 calls precede the separate final
[button state reads](button-sample.md). Login counts here exclude failed
attempts included in [the earlier tally](visibility-probes.md).
A separate [presence experiment](presence.md) located most time before
a heartbeat update. These six archives cannot assign that fraction to
the same cause. Next use [the dashboard return experiment](dashboard-return.md)
to separate app delay from driver return time. Keep late, missing and
dropped signal checks and the current timeout.

Across the six CORE-463 attempts, 12 grouped reads returned normally
with mismatches in 120,049.6 ms. In `s8295-chad-pairedcss`, test.waits
controller seq 5241 ranks 1 and 2 recorded 10,001.7 and 10,001.2 ms.
The two failed expect_together steps s45 and s92 have intervening
clicks, including s48 and s49. Preserve both observations. These
durations overlap the failed steps. In that run the next two entries
are successful expect_visible calls at seq 1189 (9,707.1 and 8,740.3 ms).
Rank gives the position in the event, never chronological step order.

## Reader contract and verification

[WaitPeaks](../../../../src/testence/timing_peaks.py) runs during
[the timing projection](../../../../src/testence/timing.py). The shared
[attempt identity](../../../../src/testence/timing_attempts.py) must
match the active worker. Each wait summary has at most five samples.
With ties ordered by worker, sequence and local rank, any omitted call
has at least five predecessors. Keep at most five candidates and one
previous reference per worker. Validate all samples even at limit one.
Counts and durations for each remaining outcome or grouped condition
must fit under the last saved duration. This checks consistency with
the recorded summaries. It cannot reconstruct missing events or verify
a fabricated distribution that preserves the totals.

The new field omits labels, test identities and targets. Only the
bounded operation vocabulary, engine outcome, optional grouped condition,
duration and location are exposed. A returned call does not prove a UI
result. Missing top samples throughout omit the field. Mixed coverage,
inconsistent samples or incomplete attempts suppress the ranking.
The anonymous aggregate stays unchanged.

* Compared all previous JSON fields including types and the previous
  rendered text after removing the new field on 85 archives with
  104,526 reconciled events. 75 exposed a list and 10 omitted the field.
* Independently sorted 10,720 saved samples from the two 1,000-case
  four-worker archives and the six 24-case NextDish runs. All eight
  rankings agreed at five and at one, including inspect at the default
  limit. Four paired comparisons exposed both sides. Scale runs
  `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e` each
  put four failed expect_text calls first.
* Ruff format and lint passed across 576 files after sorting imports.
  Mypy passed on 162 source files and four changed Python files.
  AST counted [37 new cases](../../../../tests/test_timing_peaks.py).
  Pytest, synthetic damage controls and Chromium are pending under
  the primary laptop background policy. No runtime speedup claimed.
  No new run ID. Last saved NextDish run `s8295-chad-pairedcss` has
  20 verified cases and violations at CORE-455 s131, CORE-463 s45,
  CORE-458 s82 and CORE-464 s142. The commands below specify the exact
  archived ledger and clock paths and fresh output locations.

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
from collections import Counter
import re
from poll_context import read_steps
totals=Counter()
records=[]
from statistics import median
for path in groups[1]:
    events=metrics.read_raw_run(path)
    good={e["proof_id"] for e in events if e["kind"]=="test.end" and e["status"]=="passed"}
    clocks=json.loads((z/path.name.removesuffix("-pairedcss")/path.name/"step-clock.json").read_text())
    read_steps(events,clocks,path.name,require_totals=True)
    ops_by_seq={seq:ops for seq,total,own,ops in clocks}
    waits={e["proof_id"]:e for e in events if e["kind"]=="test.waits" and e["proof_id"] in good}
    starts={(e["proof_id"],e["step"]):e for e in events if e["kind"]=="step.start"}
    rows=[e for e in events if e["kind"]=="step.end" and e["proof_id"] in good]
    grouped=Counter()
    for e in rows:
        a=starts[e["proof_id"],e["step"]]
        method=(e.get("operation") or {}).get("method")
        if method in ("expect_enabled","expect_disabled"):group="state"
        elif method=="expect_visible":
            group="presence" if e["case_id"].endswith("443") and e["step"] in ("s48","s52") else "bound"
        elif method is None and a["intent"]=="expect "+str(a.get("target"))+" visible":
            group="login" if e["step"]=="s6" else "unbound"
        else:continue
        assert e["status"]=="ok" and not e["children"] and not a.get("weakenings")
        n,ns,errors=ops_by_seq[e["seq"]]["wait_for"]
        assert n==1+errors
        grouped[e["proof_id"]]+=1
        records.append((group,n,ns))
        if group=="presence":
            peaks=[r for r in waits[e["proof_id"]]["top"] if r["op"]=="expect_visible" and r["detail"]==a["target"]]
            assert len(peaks)==1 and peaks[0]["ok"] is True
            totals["presence"]+=round(peaks[0]["ms"]*10)
    for proof,row in waits.items():
        by=row["by_op"]["expect_visible"]
        assert grouped[proof]==by["n"]==by["outcomes"]["ok"]["n"]
        assert "visibility_probes" not in by
        totals["total"]+=round(by["ms"]*10)
        totals["case443"]+=round(by["ms"]*10) if row["case_id"].endswith("443") else 0
    print(path.name,len(waits),sum(grouped.values()),totals["presence"]/10,flush=True)
print(totals,round(100*totals["presence"]/totals["total"],2))
for group in sorted(set(row[0] for row in records)):
    keep=[(n,t/1e6) for k,n,t in records if k==group]
    print(group,len(keep),sum(n for n,t in keep),round(sum(t for n,t in keep),3),round(median(t for n,t in keep),3))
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
total=0
for path in groups[1]:
    events=[e for e in metrics.read_raw_run(path) if str(e.get("case_id")).endswith("core-463")]
    waits,=[e for e in events if e["kind"]=="test.waits"]
    mismatches=waits["by_op"]["observe_together"]["conditions"]["mismatch"]
    assert mismatches["n"]==2
    total+=round(mismatches["ms"]*10)
    print(path.name,mismatches["ms"])
print(total/10)
for e in events:
    if e["kind"]=="step.end" and (e["status"]=="fail" or e["step"] in ("s48","s49")):
        print(e["step"],e["seq"],e["status"],(e.get("operation") or {}).get("method"),e.get("duration_ms"))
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
from testence import application,metrics
from testence.evidence.reconcile import _reconcile
from testence.timing_waits import OPERATIONS
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
old=prior("timing","987f9bc7adab968444a3fead4cb6a275284c0c5b")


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


counts=Counter()
samples=[]
for i,path in enumerate(paths):
    rows,ends=_reconcile(metrics.read_raw_run(path),copy_events=False)
    counts["events"]+=len(rows)
    before=old._from_reconciled(path,rows,ends)
    after=timing._from_reconciled(path,rows,ends)
    base=dict(after)
    peaks=base.pop("slowest_waits","absent")
    counts["absent" if peaks=="absent" else "invalid" if peaks is None else "ranked"]+=1
    compare(base,before,str(path))
    assert timing.render(base)==old.render(before)
    if i>=8:continue
    waits=[e for e in rows if e["kind"]=="test.waits"]
    items=sorted([(-r["ms"],e["worker"],e["seq"],j,r) for e in waits for j,r in enumerate(e["top"],1)])
    expected=[dict(op=r["op"] if r["op"] in OPERATIONS else "other",ms=-ms,worker=w,seq=s,rank=j,
             outcome="ok" if r["ok"] else "failed",**({"condition":r["condition"]} if "condition" in r else {})) for ms,w,s,j,r in items[:5]]
    compare(peaks,expected,str(path))
    assert timing.load(path,profile_limit=1)["slowest_waits"]==expected[:1]
    assert application.inspect_run(path,include_timing=True)["timing"]["slowest_waits"]==peaks
    assert "test.waits " in timing.render(after)
    samples.append(after)
    print(path.name,len(waits),len(items),[r["ms"] for r in peaks],flush=True)
for a,b in zip(samples[::2],samples[1::2]):
    diff=timing.compare(a,b)
    for k,r in (("before",a),("after",b)):
        assert diff[k]["slowest_waits"]==r["slowest_waits"]
        assert k+" slowest individual" in timing.render(diff)
print(counts)
print([l for l in timing.render(samples[-1]).splitlines() if "test.waits " in l])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_timing_peaks.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/timing.py","src/testence/timing_attempts.py","src/testence/timing_peaks.py","tests/test_timing_peaks.py")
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
$lab="$z/s488-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
