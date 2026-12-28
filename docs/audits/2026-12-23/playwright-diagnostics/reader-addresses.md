# S8-501 · Check physical addresses during decoding

28 December 2026 on Windows 11, CPython 3.13.11, Playwright 1.62.0.
Testence `codex/outcome-scopes` against `d261b2c907f48fc775f0ff124ce2b04b71f8fbd0`.
NextDish archived revision `135437be8b459b826ef19cc776fbc177b5686580`.
No change to the application, pytest scheduling, plans, assertion IDs, CI or release.

## What changed

The [reader](../../../../src/testence/evidence/reader.py) used to revisit
every xdist record to check the file owner, physical boundaries and sequence
before sorting. It now captures those facts while adapting each record.
It still decides whether xdist rules apply after reading all files. A late
marker on one worker therefore checks earlier, unmarked siblings too.
Controller crash receipts and end validation retain the [S8-500 rules](xdist-boundaries.md).

For each canonical file, the expected event ID is the file owner followed by
a colon and the decimal position starting at 1. Positions are unique within
the file and the final colon separates the numeric suffix unambiguously.
Distinct file prefixes therefore prove global event ID uniqueness. The reader
skips populating the per-event set only when **every** address matches and
the prefixes are distinct. A collision, gap or unchecked file restores the
full duplicate search across all events. The independent pass for clocks,
run and project identity, duplicate terminal attempts and assertion checks
still runs. No proof is carried over between reads.

The first candidate also formatted addresses on ordinary single-controller
archives. In the isolated measurement it reduced validation time by 18.73%
on the scale group but increased it by 7.79% on NextDish. The retained
version keeps the original set for ordinary single-file reads. A lone
controller declaring xdist gets its entire address sequence checked even
if the marker appears late. Strict shard reading always checks owners.

## Results on archived evidence

The parent and candidate matched on 181 folders with 107,723 source records
and 107,639 logical events. Ignore only the newly generated clock of
ledger.damage during comparison. The strict physical reader matched in
177 returned results and four rejections, including exception messages.
The chronological reader inferred uniqueness on 57,178 records in 91
folders. An independent set of IDs confirmed uniqueness on each of them.
All 11 duplicate ID diagnostics, four xdist_end errors, one xdist_sequence
error and 13 worker crash records were preserved. Both incomplete runs
with missing worker ends stayed incomplete. The deleted request in
r-20261226-194507-4b3a51 still produced xdist_sequence and manifest_digest.

The scale group consists of r-20261225-202752-a55b62 and
r-20261225-202943-b3043e, each with 996 passes and four failures.
Six NextDish archives s8295-chy-pairedcss through s8295-chad-pairedcss
under tests_e2e/testence/runs each retained 20 passes and four failures.
Open steps remain CORE-455 s131, CORE-463 s45, CORE-458 s82 and CORE-464 s142.

Each pair alternated which reader ran first, after a warm read per folder.
Values in ms are medians of group sums, with minimum and maximum in parentheses.

| Phase and group | Parent | Candidate | Faster pairs |
| --- | ---: | ---: | ---: |
| Decoded checks, 2 × 1,000 cases | 252.26 (231.45–283.95) | 215.77 (208.56–251.35) | 10/10 |
| Decoded checks, 6 × NextDish | 170.92 (154.40–198.80) | 171.13 (142.50–188.89) | 6/10 |
| Full read, 2 × 1,000 cases | 1705.41 (1679.20–1728.02) | 1658.96 (1579.30–1737.16) | 4/6 |
| Full read, 6 × NextDish | 1409.10 (1282.87–1424.33) | 1337.64 (1296.50–1428.02) | 4/6 |

Decoded checks reused original bytes and parsed /2 documents, including
their existing run field. They cover file metadata, hashing, adaptation,
shard and event checks. Peak traced allocations for those steps in the
first scale archive fell from 2,930,829 to 330,661 bytes (88.7%).
The first NextDish archive used 719,285 and 719,801 bytes respectively.
These figures exclude the original buffers, parsed dictionaries and
process memory. Full reads include file access, parsing, manifest checks
and chronological ordering. Their overlapping ranges and the flat
NextDish isolated result limit the interpretation of the 2.72% and
5.07% full-read differences. No estimate for live browser time.

Ruff passed on 587 files and mypy on 162 source and two changed files.
AST counted 13 [new regression cases](../../../../tests/test_reader_addresses.py).
Pytest, Chromium and new synthetic fault execution remain pending under the
primary laptop background policy. No new run ID or independent review.
Next inspect the [144 dashboard confirmations](dashboard-samples.md)
by native call count before choosing a Playwright experiment.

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
base=z/'pytest-full365'
roots=sorted({f.parent for f in base.rglob("run-gw*.jsonl") if not any(s.endswith("current") for s in f.parts)})
from testence.evidence import reader
all_roots=list(dict.fromkeys(paths+legacy+roots))
print("folders",len(all_roots))
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior
old=prior("evidence/reader","d261b2c907f48fc775f0ff124ce2b04b71f8fbd0")
from testence.evidence.reconcile import reconcile_events
def clean(rows):
    for e in rows:
        if e["kind"]=="ledger.damage":e.pop("ts",None)
    return rows
stats=Counter()
issues=Counter()
measure=reader._event_issues
shortcuts=[]
def observe(events,**kwargs):
    shortcuts.append((kwargs["unique_addresses"],len(events)))
    return measure(events,**kwargs)
reader._event_issues=observe
for root in all_roots:
    previous=clean(old.read_run_ledgers(root))
    shortcuts.clear()
    current=clean(reader.read_run_ledgers(root))
    assert len(shortcuts)==1
    used,size=shortcuts[0]
    if used:
        stats["fast_runs"]+=1
        stats["fast_events"]+=size
        assert len({e["event_id"] for e in current if e["kind"]!="ledger.damage"})==size
    assert current==previous,root.name
    new=reconcile_events(current)
    assert new==reconcile_events(previous)==reconcile_events(new)
    errors=[e for e in current if e["kind"]=="ledger.damage"]
    issues.update(e["integrity_code"] for e in errors)
    stats["records"]+=len(current)-len(errors)
    stats["logical"]+=len(new)
    stats["crashes"]+=sum(r["kind"]=="worker.crash" for r in current)
    if root in paths[:8] or any(e["integrity_code"].startswith("xdist_") for e in errors):
        print(root.name,new[-1]["run_status"],new[-1]["passed"],[e["integrity_code"] for e in errors])
    def strict(mod):
        try:return clean(mod.read_pytest_shards(root))
        except mod.LedgerIntegrityError as exc:return str(exc)
    first=strict(old)
    assert first==strict(reader)
    stats["rejected" if isinstance(first,str) else "strict"]+=1
print(stats,issues)
assert stats["records"]==107723 and issues["xdist_end"]==4 and issues["xdist_sequence"]==1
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
old=prior("evidence/reader","d261b2c907f48fc775f0ff124ce2b04b71f8fbd0")
from testence.evidence.reconcile import reconcile_events
import gc,statistics,time,tracemalloc
from unittest.mock import patch
def scan(mod,files):
    events=[]
    issues=[]
    opts={} if mod is old else {"check_addresses":len(files)>1 or files[0].name!="run.jsonl"}
    snapshots={f.name:mod._read_shard(f,events,issues,serial=False,**opts) for f in files}
    extra={}
    if mod is old:
        issues.extend(mod._shard_issues(events,snapshots,pytest_shards=False))
    else:
        issues.extend(mod._shard_issues(snapshots,pytest_shards=False))
        extra["unique_addresses"]=mod._unique_addresses(snapshots)
    more,summary=mod._event_issues(events,check_order=len(files)==1,check_merge=len(files)>1,**extra)
    assert not issues and not more
    return len(events),summary.in_order,summary.typed_merge
for group in groups:
    loops=[[0.,0.] for _ in range(10)]
    peak=[0,0]
    for root in group:
        files=reader.ledger_paths(root)
        data={f:f.read_bytes() for f in files}
        parsed={f:reader._parse_complete_prefix(f,raw) for f,raw in data.items()}
        assert all(e.get("v")=="testence/2" and "run" in e for rows,_ in parsed.values() for e in rows)
        def decoded(path,raw):
            assert raw is data[path]
            return parsed[path]
        with patch.object(Path,"read_bytes",lambda f:data[f]),patch.object(old,"_parse_complete_prefix",decoded),patch.object(reader,"_parse_complete_prefix",decoded):
            assert scan(old,files)==scan(reader,files)
            gc.collect()
            for i in range(len(loops)):
                for j in (i%2,1-i%2):
                    mod=(old,reader)[j]
                    t=time.perf_counter_ns()
                    scan(mod,files)
                    loops[i][j]+=(time.perf_counter_ns()-t)/1e6
            if root==group[0]:
                for j,mod in enumerate((old,reader)):
                    gc.collect()
                    tracemalloc.start()
                    scan(mod,files)
                    peak[j]=tracemalloc.get_traced_memory()[1]
                    tracemalloc.stop()
    a,b=map(statistics.median,zip(*loops))
    print(len(group), round(a,3),round(b,3),round(100*(1-b/a),2),sum(x>y for x,y in loops),peak,flush=True)
    print("ranges",[(round(min(x),2),round(max(x),2)) for x in zip(*loops)],flush=True)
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
old=prior("evidence/reader","d261b2c907f48fc775f0ff124ce2b04b71f8fbd0")
from testence.evidence.reconcile import reconcile_events
import time,statistics
for group in groups:
    loops=[[0.,0.] for _ in range(6)]
    for root in group:
        assert old.read_run_ledgers(root)==reader.read_run_ledgers(root)
        for i in range(len(loops)):
            for j in (i%2,1-i%2):
                run=(old,reader)[j]
                t=time.perf_counter_ns()
                result=run.read_run_ledgers(root)
                loops[i][j]+=(time.perf_counter_ns()-t)/1e6
                del result
    print("ranges",[(round(min(x),2),round(max(x),2)) for x in zip(*loops)],flush=True)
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
node=ast.parse(Path("tests/test_reader_addresses.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/evidence/reader.py","tests/test_reader_addresses.py")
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
$lab="$z/s501-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_reader_addresses.py tests/test_assurance_scope.py tests/test_xdist_boundaries.py tests/test_shared_inventory.py tests/test_ui_policy.py tests/test_reconcile_variants.py tests/test_each_evidence.py tests/test_each_handoff.py tests/test_worker_replacement.py tests/test_variant_collection.py tests/test_ui_interrupted_writes.py tests/test_pytest_lifecycle.py tests/test_plugin_opt_in.py tests/test_debug_cycle.py tests/test_retry_workers.py tests/test_manifest_completion.py tests/test_reader_provenance.py tests/test_serial_ledger.py tests/test_reader_snapshot.py tests/test_reader_order.py tests/test_reader_merge.py tests/test_metrics.py tests/test_run_projection.py tests/test_variant_comparison.py tests/test_comparison_merge.py tests/test_timing_workload.py tests/test_manifest_checkpoints.py tests/test_startup_cost.py tests/test_wire_encoding.py tests/test_evidence_durability.py tests/test_collection_redaction.py tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
