# S8-494 · Final tests, earlier attempts and simultaneous warnings

28 December 2026 on Windows 11, CPython 3.13.11, Node 22.22.0,
Playwright 1.62.0. Testence `codex/outcome-scopes` against
`73722e2efc56151a0e93fa16cd09190520ce5b1f`. Archived NextDish
`135437be8b459b826ef19cc776fbc177b5686580`. Report and tests only.
No changes to the execution engine, CI, application, plan or verdicts.

## Why totals differed

The [HTML view](../../../../src/testence/report/html.py) counted attempt
cards under tests, while [reconciliation](../../../../src/testence/evidence/reconcile.py)
counts each terminal outcome excluding attempts marked rerun. Use the
six recorded outcome counts for tests. Show attempts and reruns separately,
including a RERUN label on earlier attempts. Keep every card, proof
and failed step. Missing or invalid totals and missing duration display
a dash. Keep the two warning elements independent so a change of target
and an incomplete run can both be reported. Escape timing and token
estimates before insertion as HTML, including text from legacy records.

## Archive observations and limits

Counted 104,551 reconciled events in 90 local archives. In each, the
six status counts equalled final attempts. The number of cards matched
final attempts plus reruns. 63 archives had a difference between the
old tests figure and the final total. The 126 earlier attempts were
all outside the two scale runs and six NextDish runs.

| Sample | Final tests | Earlier attempts | Cards |
| --- | ---: | ---: | ---: |
| Scale | 2,000 | 0 | 2,000 |
| NextDish | 144 | 0 | 144 |
| Other archived controls | 204 | 126 | 330 |
| Total | 2,348 | 126 | 2,474 |

75 incomplete runs reported 80 integrity issues. Eight durations were
unavailable. The five [legacy archives](report-json.md) each retained
one integrity warning. None of the 90 archives included a target change.
The overlap defect was visible in the template's two writes to the
same textContent. Browser verification of that combination is pending.
The archive calculation checks the inputs and totals, not the live DOM.

Ruff passed on 581 files. Mypy passed on 162 source files and two
changed files after typing mixed event fields. Node parsed the inline
script with the event placeholder replaced by an empty array, without
executing the script. AST counted [eight new browser cases](../../../../tests/test_report_warnings.py).
The warning matrix uses EvidenceWriter and render_report. The field and
attempt cases exercise the report directly with reconciled input.
Pytest and Chromium remain pending under the primary laptop background
policy. No new run ID. The last NextDish archive `s8295-chad-pairedcss`
retains 20 verified cases and violations at CORE-455 s131, CORE-463 s45,
CORE-458 s82 and CORE-464 s142. The scale archives are
`r-20261225-202752-a55b62` and `r-20261225-202943-b3043e`.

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
$env:PYTHONPATH="$fw/src"
$OutputEncoding=[Text.UTF8Encoding]::new($false)
$script=@'
from testence.report.html import _TEMPLATE
part=_TEMPLATE.split("<script>")[1].split("</script>")[0]
assert part.count("__EVENTS__")==1
print(part.replace("__EVENTS__","[]"))
'@ | & $tv -B -
if($LASTEXITCODE){throw 'extract script'}
$script | node --check -
if($LASTEXITCODE){throw 'report JS'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
sys.path.insert(0,str(Path("src").resolve()))
from testence import timing
from poll_context import ARCHIVES
groups=[[next((z/"scale306"/name/"runs").iterdir()) for name in ("0-full","0-shell")],[suite/"runs"/tag for tag in ARCHIVES]]
from testence.metrics import load_run
from testence.export import LoadedRun
from testence.evidence.reconcile import _reconcile
from testence.report import html
from time import perf_counter_ns as clock
from collections import Counter
import hashlib,importlib
sys.path.insert(0,str(p.parent/"collection-guard"))
from attempt_projection import prior,compare
san=importlib.import_module("testence.evidence.sanitize")
old=prior("evidence/sanitize","2d066483bfaed84457ade357ed7236629e0ffdad")
base=z/'pytest-full365'
names=['test_export_and_report_redact_0','test_export_masks_email_next_t0',
 'test_export_applies_the_policy0/with-policy','test_export_applies_the_policy0/plain',
 'test_fragment_policy_is_reappl0']
legacy=[base/name/"runs/r-legacy" for name in names]

from collections import Counter
paths=[p for group in groups for p in group]
for f in sorted(z.glob('pytest-full*/rerun-consumer*/runs/*/run.jsonl')):
    if any(s.endswith("current") for s in f.parts):continue
    if 'pytest-full155' <= f.parents[3].name <= 'pytest-full365':paths.append(f.parent)
for tag in ("negative-proof0","test_demo_run_accepts_green_an0","test_serial_input_requires_ver*","test_torn_tail_counts_towards_*"):
    paths+=sorted({p.parent for base in (z/"pytest-full365").glob(tag) for p in base.rglob("run*.jsonl")})
assert len(set(paths))==len(paths)==85



counts=Counter()
outcomes=Counter()
by_sample=Counter()
for f in paths+legacy:
    rows=load_run(f)
    end,=[e for e in rows if e["kind"]=="run.end"]
    changed=any(e.get("changed") for e in rows if e["kind"]=="target.info" and e.get("phase")=="end")
    incomplete=end["run_status"]=="incomplete"
    outcomes[changed,incomplete]+=1
    counts["events"]+=len(rows)
    counts["damaged"]+=sum(e["kind"]=="ledger.damage" for e in rows)
    counts["issues"]+=len(end.get("integrity_errors",[]))
    duration=end.get("duration_ms")
    if type(duration) not in (int,float) or duration<0:counts["unknown_time"]+=1
    attempts={tuple(e.get(k) for k in ("project_id","case_id","variant_id","attempt_id")) if all(e.get(k) for k in ("project_id","case_id","variant_id","attempt_id")) else (e["test"],)
              for e in rows if e.get("test") and e["kind"] not in ("run.start","run.end","target.info")}
    finals=[e for e in rows if e["kind"]=="test.end" and e.get("rerun") is not True]
    repeats=sum(e["kind"]=="test.end" and e.get("rerun") is True for e in rows)
    keys=("passed","failed","broken","skipped","aborted","not_run")
    assert all(type(end[k]) is int and end[k]>=0 for k in keys)
    assert sum(end[k] for k in keys)==len(finals) and end["reruns"]==repeats
    assert len(attempts)==len(finals)+repeats
    key="NextDish" if f in groups[1] else "scale" if f in groups[0] else "other"
    by_sample[key,"reruns"]+=repeats
    by_sample[key,"finals"]+=len(finals)
    counts["rerun_ledgers"]+=int(bool(repeats))
    counts["attempts"]+=len(attempts)
    counts["finals"]+=len(finals)
    counts["repeats"]+=repeats
    counts["different"]+=len(attempts)!=len(finals)
    counts["unexpected"]+=len(attempts)!=len(finals)+repeats
    if f in legacy:
        assert len(end["integrity_errors"])==1 and incomplete
print(outcomes,counts,by_sample)
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast, math
node=ast.parse(Path("tests/test_report_warnings.py").read_text(encoding="utf-8"))
print(sum(math.prod(len(d.args[1].elts) for d in f.decorator_list) for f in node.body if isinstance(f,ast.FunctionDef) and f.name.startswith("test_")))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@("src/testence/report/html.py","tests/test_report_warnings.py")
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

Check the combined warning, earlier failures, totals, card contents and
unavailable times before measuring browser costs on the large reports.
Keep file paths and the first failing assertion from each run.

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
$lab="$z/s494-$id"
New-Item -ItemType Directory -Path $lab -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q -s tests/test_pack_settle.py::test_live_pack_has_its_own_measurement_after_an_explicit_wait --testence-headless --basetemp="$lab/live" --tb=short *> "$lab/live.log"
    if($LASTEXITCODE){throw 'two-wait control'}
    & $tv -B -m pytest -q tests/test_report_warnings.py tests/test_target_info.py tests/test_export_many.py tests/test_diagnostic_sources.py tests/test_report_script_json.py tests/test_report.py tests/test_redaction_scalars.py tests/test_ledger_redaction.py tests/test_redaction_prefixes.py tests/test_evidence_leaks.py tests/test_evidence_filtering.py tests/test_wait_summary.py tests/test_timing_peaks.py tests/test_writer_field_order.py tests/test_evidence_scale.py tests/test_evidence.py tests/test_evidence_key_checks.py tests/test_writer_event_redaction.py tests/test_history_memo.py tests/test_history_decoder.py tests/test_release_manifest.py tests/test_redaction.py tests/test_redaction_policy.py tests/test_pack_settle.py tests/test_pack.py tests/test_attempt_scopes.py tests/test_attempt_timing.py tests/test_timing_aggregate.py tests/test_reruns.py tests/test_wait_projection.py tests/test_wait_deadlines.py tests/test_visibility_probes.py tests/test_row_samples.py tests/test_timing_groups.py tests/test_inspect_timing.py tests/test_wait_outcomes.py tests/test_row_cost.py tests/test_ui_list.py tests/test_ui_together.py tests/test_negative_oracles.py tests/test_negative_proof.py tests/test_comparison.py tests/test_attempt_names.py tests/test_inspection_projection.py tests/test_combined_comparison.py --testence-headless --basetemp="$lab/controls" --tb=short *> "$lab/controls.log"
    if($LASTEXITCODE){throw 'timing controls'}
    & $tv -B -m pytest -q --basetemp="$lab/full" *> "$lab/full.log"
    if($LASTEXITCODE){throw 'full suite'}
    & $tv -B -m pytest examples -q --testence-headless --basetemp="$lab/examples" *> "$lab/examples.log"
    if($LASTEXITCODE){throw 'examples'}
} finally {
    $lock.Dispose()
}
```
