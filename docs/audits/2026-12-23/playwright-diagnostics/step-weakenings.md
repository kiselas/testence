# S8-506 · Strict evidence across both ends of a step

28 December 2026, Windows 11, CPython 3.13.11. Testence branch
`codex/outcome-scopes`, parent `cbac40614e564c8196f775186dccbdf36bc7b527`.
Archived [scale](scale.md) and [NextDish](step-sources.md) data from
Playwright 1.62.0, Chromium Headless Shell, NextDish revision
`135437be8b459b826ef19cc776fbc177b5686580`. No changes to the browser,
writer, plan, product, CI or release.

## What was at risk

The [verdict](../../../../src/testence/assurance.py) previously read only
`step.start` flags. A weakening on `step.end` could escape the verdict
even when [step comparison](step-identities.md) already excluded the step.
False, null and empty objects on the opening edge could also pass. Other
invalid shapes could split strings into characters or raise during iteration.

The attempt index now collects labels while validating membership.
Only omission and an empty array permit strict credit. Nonempty lists
of nonblank strings identify weakened actions. Other shapes produce
`invalid step weakenings` without copying the invalid payload into the reason.
Keep the pytest outcome. Preserve independent decisive failures for valid
action flags and keep skipped, aborted or unexecuted attempts inconclusive.
A non-strict observation loses every member of that UI check, including
simultaneous observations. A separate valid check can still count.

[Approved actions](../../../../src/testence/ui_policy.py) and the
[click behind a fresh read](../../../../src/testence/persistence.py)
require strict boundaries. [Action comparisons](../../../../src/testence/comparison.py)
retain closing flags when two variants both fail. The
[workload check](../../../../src/testence/timing_workload.py) independently
blocks a percentage with `non_strict_step` even with a stale verified terminal.
[Local comparisons](../../../../src/testence/timing_changes.py) still allow
other valid positions. Missing flags cannot demonstrate that a writer recorded
all its actions honestly.

## Archived results

For 181 directories, serialized logical events and workload summaries matched
the pinned parent. Across 107,639 logical events there were 19 persistence writes
and 2,744 terminals with 2,142 verified, 37 violated, 332 unverified and
233 inconclusive. The 23,421 starts had 23,338 empty arrays and 83 omissions.
All 23,415 ends omitted the field. This establishes compatibility only.
Run IDs `r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`
each retain 996 verified and four violated. The latest NextDish archive
`s8295-chad-pairedcss` retains 20 verified and four violated. Preserve
CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142. The inputs
remain ignored under `$z/scale306`, `$suite/runs` and `$z/pytest-full*`.

Two warmups and twelve alternating pairs measured verdict computation on
the same in-memory events. No I/O, browser or collection is timed.

| Input | Parent median | Candidate median | Faster pairs |
| --- | ---: | ---: | ---: |
| Two four-worker archives, 2,000 attempts | 129.61 ms | 133.72 ms | 4/12 |
| Six NextDish archives, 144 attempts | 160.52 ms | 153.08 ms | 7/12 |

An earlier draft repeating validation on every observation showed opposite
directions in eight pairs (128.56 to 121.63 ms and 145.75 to 156.01 ms).
The final version reuses validation for a fully indexed strict attempt.
No consistent speedup. Profile duplicate indexing during approved-plan review
next. Keep [live selector timing](selector-clock.md) as the browser priority.

## Verification and handoff

Ruff checked formatting and lint across 590 files. Mypy passed on 162
source files and separately on 10 changed Python files after annotating
the rejection map. Counted 94 cases by AST in
[test_step_weakenings](../../../../tests/test_step_weakenings.py), plus
[two plan cases](../../../../tests/test_ui_policy.py),
[four write cases](../../../../tests/test_persistence.py) and
[one comparison](../../../../tests/test_compare_proof_guard.py).
No new run ID. Device rules preclude background pytest and browser runs on
the primary laptop. Fault cases and the live gate remain unexecuted.
No independent review. Run these offline commands from the worktree root.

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
from testence import assurance, timing_workload
from testence.evidence import reader
import testence.evidence.reconcile as rc
from unittest.mock import patch
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="cbac40614e564c8196f775186dccbdf36bc7b527"
old=prior("assurance",rev)
old_p=prior("persistence",rev)
old_work=prior("timing_workload",rev)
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
totals=Counter()
edges=Counter()
for root in all_roots:
    raw=reader.read_run_ledgers(root)
    with patch.object(rc,"evaluate_attempt",old.evaluate_attempt), patch.dict(sys.modules,{"testence.persistence":old_p}):
        before=rc.reconcile_events(raw)
        baseline=old_work.describe(raw,before)
    after=rc.reconcile_events(raw)
    assert json.dumps(before)==json.dumps(after)
    assert json.dumps(baseline)==json.dumps(timing_workload.describe(raw,after))
    totals['events']+=len(after)
    for e in after:
        k=e.get("kind")
        if k=="test.end":totals[e.get("assurance","missing")]+=1
        if k=="persistence.write":totals["writes"]+=1
        if k in ("step.start","step.end"):
            edges[k,"absent" if "weakenings" not in e else "empty" if e["weakenings"]==[] else "other"]+=1
print(totals,edges)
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
from testence import assurance, timing_workload
from testence.evidence import reader
import testence.evidence.reconcile as rc
from unittest.mock import patch
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
rev="cbac40614e564c8196f775186dccbdf36bc7b527"
old=prior("assurance",rev)
old_p=prior("persistence",rev)
old_work=prior("timing_workload",rev)
import gc
from statistics import median
from time import perf_counter_ns
for group in groups:
    cases=[]
    def capture(events,end):
        cases.append((events,end))
        return assurance.evaluate_attempt(events,end)
    with patch.object(rc,"evaluate_attempt",capture):
        for root in group:
            rc.reconcile_events(reader.read_run_ledgers(root))
    assert all(old.evaluate_attempt(*x)==assurance.evaluate_attempt(*x) for x in cases)
    assert not any(e["kind"]=="persistence.write" for rows,end in cases for e in rows)
    times=[[],[]]
    gc.collect()
    gc.disable()
    try:
        for i in range(14):
            for j in ((0,1) if i%2==0 else (1,0)):
                fn=(old.evaluate_attempt,assurance.evaluate_attempt)[j]
                begin=perf_counter_ns()
                for rows,end in cases:fn(rows,end)
                if i>=2:times[j].append((perf_counter_ns()-begin)/1e6)
    finally:
        gc.enable()
    a,b=map(median,times)
    print(len(cases),a,b,100*(1-b/a),sum(x>y for x,y in zip(*times)))
    print([[round(v,2) for v in sample] for sample in times])
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_step_weakenings.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/assurance.py","src/testence/comparison.py","src/testence/persistence.py","src/testence/ui_policy.py","src/testence/timing_workload.py","src/testence/timing_changes.py","tests/test_step_weakenings.py","tests/test_persistence.py","tests/test_compare_proof_guard.py","tests/test_ui_policy.py")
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

On an authorized test host use a fresh directory for each series. Check
`live.log`, `controls.log`, `full.log` and `examples.log` under `$lab`.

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
$lab="$z/s506-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_step_weakenings.py tests/test_assurance.py tests/test_assurance_projection.py tests/test_capabilities.py tests/test_ui_select.py tests/test_compare_proof_guard.py tests/test_persistence.py tests/test_timing_identities.py tests/test_kernels.py tests/test_ledger_pool.py tests/test_timing_pairs.py tests/test_timing_offsets.py tests/test_timing_changes.py tests/test_timing_selection.py tests/test_profile_ranking.py tests/test_repeated_steps.py tests/test_reader_addresses.py tests/test_assurance_scope.py tests/test_xdist_boundaries.py tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
