# S8-498 · Check controller completion and selected variant identities

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `7688a35c6324ce8cc3a5cdef849d4ba4e6b854bc`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the browser, application, CI, plan, claim IDs or writer.

## Reader contract

The [v2 manifest schema](../../../../src/testence/contracts/schemas/run-manifest.schema.json)
requires run_status, exit_code and completed_at when status is complete.
The [reader](../../../../src/testence/evidence/reader.py) used to accept
their omission when the file set, byte sizes, digests and enclosing
identifiers matched. The writer copies the controller's terminal fields
before reconciliation. A worker can report a worse outcome later in the
logical projection. Use the last physical controller records encountered
during parsing, independent of clock order. No extra shard or manifest read.

| Damage code | Reason |
| --- | --- |
| manifest_completion | A complete checkpoint has no run.end in run.jsonl |
| manifest_run_status | Missing, empty or conflicting status |
| manifest_exit_code | Missing, wrong type or conflicting code, including booleans |
| manifest_completed_at | Missing or invalid zoned calendar time, or differing dated controller stamp |
| manifest_selected_count | Invalid or inconsistent controller selection count |
| manifest_selection | Invalid array, lost case, reordered or replaced identity |

For a direct writer with no status or exit code, expect unknown and null.
An arbitrary legacy ordering key cannot validate a timestamp. The manifest
still needs a valid zoned date and time. Canonical writer times must match
textually. No general JSON Schema validator is loaded on this path.
When controller cases exist compare project_id, case_id, variant_id
and nodeid in order, preserving multiplicity. Later redaction can change
titles and expected values. A changed identity is unverifiable and fails
closed. Keep direct node-only selection and worker-only collection separate.
A manifest cannot independently prove a case omitted from both sources.
No claim of authenticity if someone rewrites both records and digests.

Normal readers add damage events. Reconciliation marks the run incomplete.
Serial review raises LedgerIntegrityError. The
[comparison path](../../../../src/testence/variant_comparison.py)
now reports missing terminal fields as soon as the physical run.end is
encountered, so a subsequent damage record cannot hide the existing
missing-field diagnostic. Updated the hand-built
[negative proof fixture](../../../../tests/test_negative_proof.py) to
provide the three required fields and a deterministic shared timestamp.
Kept the positive CLI exit and exact missing-variant assertions intact.

## Archive checks and remaining evidence

From the same [90 archived folders](manifest-checkpoints.md), 89 contained
a manifest. There were 88 controller ends matching the timestamp, status
and code, including 78 failed, five passed and five unknown statuses.
75 controller collections had 343 matching case rows and counts.
The two scale runs r-20261225-202752-a55b62 and r-20261225-202943-b3043e
have worker-only selection. The last of the six [NextDish runs](poll_context.py),
s8295-chad-pairedcss, retains 20 verified cases and violations at CORE-455
s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

Read every folder with both revisions. Only the timestamps of generated
damage events were excluded. All 104,543 ordinary records matched,
including order. 89 complete reader outputs matched. The remaining
ordered fixture from [the serial reader controls](../../../../tests/test_serial_ledger.py)
had its controller ledger renamed to a worker ledger. It already had
manifest_shards and now also reports manifest_completion. All previous
damage codes were preserved. Current raw event count including 18
diagnostics is 104,561. This includes physical worker boundaries before
the logical merge. No additional damage on either scale run or NextDish.

Median time for both additional checks on already decoded data was 2.253 µs
per scale manifest and 27.302 µs per NextDish manifest with 24 selected
cases. Measured 12 rounds after two warm rounds, 250 passes per group
per round. Excludes parsing, storage, snapshot capture and reconciliation.
This does not predict the cost for a serial 1,000-case inventory.

Ruff passed on 584 files. Mypy passed on 162 source and four changed
files. AST counted 40 [new cases](../../../../tests/test_manifest_completion.py).
The newly authored synthetic faults, pytest and Chromium remain pending
under the primary laptop background policy. No new run ID. Next examine
how the [reconciler](../../../../src/testence/evidence/reconcile.py)
handles two complete but inconsistent worker inventories under load,
especially an equal-count substitution. Preserve worker replacement,
redistribution, reruns and the separate each-mode rules.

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
stats=Counter()
for root in paths+legacy:
    path=root/"manifest.json"
    if not path.is_file():continue
    doc=json.loads(path.read_bytes())
    ctr=root/"run.jsonl"
    if not ctr.exists():
        stats["worker only"]+=1
        continue
    records=[]
    with ctr.open("rb") as f:
        for line in f:
            if b'collection.end' in line or b'run.end' in line:
                try:record=json.loads(line)
                except (UnicodeDecodeError,ValueError):continue
                if isinstance(record,dict):records.append(record)
    finals=[r for r in records if r["kind"]=="run.end"]
    selected=[r for r in records if r["kind"]=="collection.end"]
    stats["run.end",len(finals)]+=1
    stats["collection.end",len(selected)]+=1
    if finals:
        last=finals[-1]
        stats["status",doc["run_status"]]+=1
        stats["ts match"]+=int(doc["completed_at"]==last.get("ts"))
        stats["status match"]+=int(doc["run_status"]==(last.get("run_status") or "unknown"))
        stats["exit match"]+=int(doc["exit_code"]==last.get("exit_code"))
    if selected:
        last=selected[-1]
        stats["has selected"]+=int("selected" in doc)
        stats["same cases"]+=int(doc.get("selected")==last.get("cases"))
        stats["same count"]+=int(doc.get("selected_count")==last.get("selected"))
        for case in last.get("cases",[]):
            stats[tuple(k for k in ("project_id","case_id","variant_id","nodeid") if k in case)]+=1
print(stats)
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
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
from testence.evidence import reader
old=prior("evidence/reader","7688a35c6324ce8cc3a5cdef849d4ba4e6b854bc")
stats=Counter()
issues=Counter()
def canonical(rows):
    for e in rows:
        if e["kind"]=="ledger.damage":e.pop("ts",None)
    return rows
for folder in paths+legacy:
    previous=canonical(old.read_run_ledgers(folder))
    current=canonical(reader.read_run_ledgers(folder))
    stats["events"]+=len(current)
    if current!=previous:
        delta=codes(current)-codes(previous)
        assert delta==Counter(manifest_completion=1)
        assert not (folder/"run.jsonl").exists()
        assert codes(previous)==Counter(manifest_shards=1)
        assert [e for e in previous if e["kind"]!="ledger.damage"]==[e for e in current if e["kind"]!="ledger.damage"]
    stats["matching_records"]+=sum(e["kind"]!="ledger.damage" for e in current)
    stats["equal"]+=int(current==previous)
    stats["runs"]+=1
    def codes(rows):return Counter(e["integrity_code"] for e in rows if e["kind"]=="ledger.damage")
    issues.update(codes(current))
    if current!=previous:
        print(folder.name,codes(previous),codes(current))
print(stats,issues)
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
from statistics import median
from time import perf_counter_ns
for group in groups:
    captured=[]
    for root in group:
        doc=json.loads((root/"manifest.json").read_bytes())
        snapshot=reader._read_shard(root/"run.jsonl",[],[],serial=False)
        captured.append((doc,snapshot))
    rounds=[]
    for i in range(-2,12):
        t=perf_counter_ns()
        for _ in range(250):
            for doc,snapshot in captured:
                assert not reader._completion_issues(doc,snapshot)
                assert reader._selection_issue(doc,snapshot) is None
        if i>=0:rounds.append((perf_counter_ns()-t)/(250*len(captured)*1000))
    print(len(group), "microseconds per manifest",round(median(rounds),3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_manifest_completion.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/reader.py","src/testence/variant_comparison.py","tests/test_manifest_completion.py","tests/test_negative_proof.py")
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

The live control, regression set, full suite and examples have separate
fresh directories with a log per stage. Stop at the first failing command.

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
$lab="$z/s498-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
