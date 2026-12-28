# S8-500 · Preserve evidence of incomplete worker files

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `6c31c5600195fb4fece7db47ead8b6345bfeb5bd`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, pytest scheduling, plans, assertion IDs, CI or release.

## What was missed

In the archived controls under outputs/s8155-20261221/pytest-full365,
each bad run had two workers without run.end. Both manifests described the
remaining files correctly. The controller ended and every test had a final
result. [Variant comparison](../../../../tests/test_variant_comparison.py)
already refused those inputs. The general report still showed success.

| Archived control | Previous | Now | Additional evidence |
| --- | --- | --- | --- |
| test_invalid_worker_evidence_e3/bad | passed, 4 passes | incomplete, 4 passes | xdist_end twice |
| test_invalid_worker_evidence_l3/bad | passed, 2 passes | incomplete, 2 passes | xdist_end twice |
| test_dropped_write_is_rejected1/r-20261226-194507-4b3a51 | incomplete, manifest_digest | incomplete, manifest_digest retained | xdist_sequence |

The last [control](../../../../tests/test_ui_attempt_writes.py) removed
a request from gw1. Its 23rd record has sequence number 24. A gap proves
missing or displaced evidence. The specific request is known from the
control, and cannot be inferred from the gap alone.

## Verification boundary

The [reader](../../../../src/testence/evidence/reader.py) retains the
physical range of each decoded file. A distribution marker on a start or
collection enables checks across all files, including unmarked siblings.
It checks the file owner, consecutive sequence and event ID, a unique
initial start and a unique final end before the clock merge. Repeated
resolved ledger names are rejected to avoid replacing an earlier range.
The strict pytest comparison reader still raises on an owner mismatch.
General reading reports damage and retains the available outcomes.

Only an original controller crash record for that worker can account for
an absent worker end. It cannot authorize an early or synthetic end.
No extra file opens are required. The logical projection has only one
run.end, so repeating the projection does not reapply physical checks.
These checks do not detect a wholesale rewrite of consistent files or
prove the contents of a lost event. Direct writers without a distribution
marker retain their existing boundary protocol.

[UI review](../../../../src/testence/ui_policy.py) propagates the new
integrity failures to matching plans. Only allowlisted codes are displayed.
The [interrupted-write control](../../../../tests/test_ui_interrupted_writes.py)
now separately requires the S8-499 shared collection warning on both plans
and keeps the prior exact per-plan attribution checks.

## Archived comparison

Of 181 folders, 77 declared xdist, with 255 files and 57,173 original records.
Of 178 worker files, 161 had both boundaries, including 15 idle workers.
The controller identified 13 crashed workers. Four unexplained missing ends
account for both status changes. Across the full set, 107,723 source records
matched in order and value. The integrity code counts were identical in
178 folders, the run status in 179. All 181 logical projections were stable
when reconciled again. All original crash runs retained their records and
results, including r-20261226-193910-7419a1 with one pass and one abort,
and r-20261226-193912-c8f05c with three passes and one abort after replacement.

The four-worker controls r-20261225-202752-a55b62 and r-20261225-202943-b3043e
retained 996 passes and four failures each. The six NextDish archives
s8295-chy-pairedcss through s8295-chad-pairedcss under tests_e2e/testence/runs
retained 20 passes and four failures apiece. Outstanding steps remain
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.
No new live run ID or change in verified product coverage.

Five alternating pairs after one warm read per reader and folder, in ms.
Each sample sums read_run_ledgers for a group, including file access and
ordering. Reconciliation and browser execution are outside the timing.

| Group | Parent median | Candidate median | Candidate faster |
| --- | ---: | ---: | ---: |
| 2 × 1,000 cases | 1671.874 | 1668.655 | 1/5 |
| 6 × NextDish | 1309.050 | 1326.641 | 3/5 |

Direction varies across pairs. No reliable speed or full-suite estimate.
Next compare moving the physical checks into the existing parse pass.
Require identical records, damage codes and confirmed crash behavior.

Ruff passed on 586 files. Mypy passed on 162 source and five changed files.
AST counted 19 [physical controls](../../../../tests/test_xdist_boundaries.py)
plus one new [UI review control](../../../../tests/test_ui_policy.py) by
inspection. Pytest and live Chromium execution are pending under the
primary laptop background policy. No external review was obtained.

## Reproduce from D:/Projects/testence-s873

The archive command combines the original inventory and gap scans using
the parent reader, then compares the final reader and measures both.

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
from testence.evidence.writer import EvidenceWriter,ledger_paths
from testence.evidence.sanitize import recorded_policy,sanitize
from collections import Counter
import hashlib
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reader","6c31c5600195fb4fece7db47ead8b6345bfeb5bd")
from testence.evidence.reconcile import reconcile_events
from testence.evidence.reconcile import reconcile_events
counts=Counter()
patterns=Counter()
for root in all_roots:
    rows=old._read_ledgers(root,serial=False)
    if not any(r.get("xdist_dist") for r in rows):continue
    counts["runs"]+=1
    final=reconcile_events(rows)[-1]
    crashed={r.get("crashed_worker") for r in rows if r["kind"]=="worker.crash" and r.get("worker")=="controller"}
    for path in ledger_paths(root):
        worker=path.stem[4:] if path.name!="run.jsonl" else "controller"
        members=[r for r in rows if r.get("worker")==worker]
        starts=[r for r in members if r["kind"]=="run.start"]
        ends=[r for r in members if r["kind"]=="run.end"]
        rc=[r for r in members if r["kind"]=="test.end"]
        collections=[r for r in members if r["kind"]=="collection.end"]
        pattern=(worker=="controller",len(starts),len(ends),worker in crashed,len(collections),not rc)
        patterns[pattern]+=1
        counts["shards"]+=1
        counts["events"]+=len(members)
        bad=(not members or len(starts)!=1 or members[0]["kind"]!="run.start" or len(ends)!=int(worker not in crashed) or (ends and members[-1]["kind"]!="run.end"))
        if bad:
            print(root.relative_to(base).parts[0],root.name,worker,pattern,final["run_status"],final["passed"],[e["code"] for e in final.get("integrity_errors",[])])
        if members and not all(type(r["seq"]) is int and r["seq"]==i and r["event_id"]==f"{worker}:{i}" for i,r in enumerate(members,1)):
            counts["bad seq"]+=1
            print(root.relative_to(base).parts[0],root.name,worker,final["run_status"],[(i,e["seq"],e["kind"]) for i,e in enumerate(members,1) if type(e["seq"]) is not int or e["seq"]!=i or e["event_id"]!=f"{worker}:{i}"][:5])
print(counts,patterns)
stats=Counter()
def codes(rows):return Counter(e["integrity_code"] for e in rows if e["kind"]=="ledger.damage")
for folder in all_roots:
    previous=old.read_run_ledgers(folder)
    current=reader.read_run_ledgers(folder)
    raw=[r for r in current if r["kind"]!="ledger.damage"]
    assert raw==[r for r in previous if r["kind"]!="ledger.damage"]
    stats["records"]+=len(raw)
    assert not codes(previous)-codes(current)
    delta=codes(current)-codes(previous)
    new=reconcile_events(current)
    before=reconcile_events(previous)
    assert new==reconcile_events(new)
    observed=before[-1]["run_status"],new[-1]["run_status"]
    if delta or observed[0]!=observed[1]:
        print(folder.relative_to(base).parts[0],folder.name,delta,observed,new[-1]["passed"],[e["code"] for e in new[-1].get("integrity_errors",[])])
    stats["same_codes"]+=int(not delta)
    stats["same_status"]+=int(observed[0]==observed[1])
    if folder in paths[:8] or any(r["kind"]=="worker.crash" for r in raw):
        assert current==previous and new==before
        print(folder.name,observed[-1],new[-1]["passed"],new[-1].get("aborted"))
print(stats)
assert stats==Counter(records=107723,same_codes=178,same_status=179)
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reader","6c31c5600195fb4fece7db47ead8b6345bfeb5bd")
from testence.evidence.reconcile import reconcile_events
import time,statistics
for group in groups:
    loops=[[0.,0.] for _ in range(5)]
    for root in group:
        assert old.read_run_ledgers(root)==reader.read_run_ledgers(root)
        for i in range(len(loops)):
            for j in (i%2,1-i%2):
                run=(old,reader)[j]
                t=time.perf_counter_ns()
                result=run.read_run_ledgers(root)
                loops[i][j]+=(time.perf_counter_ns()-t)/1e6
                del result
    a,b=map(statistics.median,zip(*loops))
    print(len(group), round(a,3),round(b,3),round(100*(b/a-1),2),sum(x>y for x,y in loops),flush=True)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_xdist_boundaries.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/reader.py","src/testence/ui_policy.py","tests/test_xdist_boundaries.py","tests/test_ui_interrupted_writes.py","tests/test_ui_policy.py")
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

## Next proving command on an authorized interactive host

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
$lab="$z/s500-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_xdist_boundaries.py tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
