# S8-431 · CSS search and the cost of the next diagnostic

Testence parent `775cca13dcd731d2f3508790e14f303103cb43a8` on
`codex/outcome-scopes`. Windows, 2026-12-27. Python 3.13.11, Playwright
1.62.0, Node 22.22.0. NextDish `135437be8b459b826ef19cc776fbc177b5686580`.
No edits to the app, test plan or CI. No release.

## Where the time went

[Six archived runs](text-sync.md), 24 cases each. Aligned 2,850 bound
successful text assertions with step timers. Three CSS shapes account
for 33,925.911 ms of 54,410.425 ms inside send. Of those 33,199.778 ms
belong to steps with multiple sends. This includes application waits.
The ledgers do not capture selector match counts or renderer CPU.

| Shape | Steps | Multiple sends | Total send ms | Multiple-send steps ms |
|---|---:|---:|---:|---:|
| Summary total | 390 | 213 | 15,552.848 | 14,859.960 |
| Section by direct heading, row span | 138 | 138 | 11,217.852 | 11,217.852 |
| First metric | 84 | 78 | 7,155.211 | 7,121.966 |

The [four earlier diagnostic archives](fingerprint-cost.md) time fresh
fingerprint reads separately. Joined all 2,432 successful steps in each
run by sequence. The same 90 positions on seven selectors fit the new
syntax in every run. 81 follow text, one follows visibility and eight
lack a method label. All 90 returned a fingerprint. Timings are costs
of the previous reads. Actual savings and match counts remain unknown.

| Run suffix | Two ancestors, 76 reads, ms | Qualified tag, 14 reads, ms | Total ms |
|---|---:|---:|---:|
| k | 336.437 | 60.820 | 397.258 |
| l | 314.928 | 51.763 | 366.691 |
| n | 251.213 | 40.908 | 292.121 |
| o | 220.291 | 44.589 | 264.881 |

## Changes

* `src/testence/engine/playwright_wait.py` adds a diagnostic-only grammar
  for two class/ID ancestors or one tag qualified by class/ID. Existing
  version, exact locator, scope and trace gates remain. No change to
  outcome eligibility or the assertion's native selector.
* `src/testence/engine/playwright_cdp.py` searches light DOM first. On
  crossing each open shadow boundary, consume the longest ancestor prefix
  matched on that host's path. A single element carrying two classes
  cannot replace two ancestors. Only the remaining suffix enters that
  shadow root. Sibling hosts start with independent conditions.
* `tests/test_fingerprint_reuse.py` adds 18 controls including duplicate
  order, sibling branches, changed ancestry, private text and fallbacks.
  Clarified existing optional store reads and the expected dictionary
  after mypy found four issues. The new lab record also needed a type.
* [Paired measurement](descendant_cost.py) compares the original scan
  eligibility rule with the candidate on the same live document. It
  checks each full fingerprint against an independent Playwright read
  and replaces the first element's text on every block. Alternate arms
  on 1, 50 and 500 matches, 12 pairs of 20 reads after a warm-up.

Collected SwarmLift review 39, snapshot
`425dd1909ba8d5bbce16e651eac20aecf2b03e09ac2f05b676d34b66b4a11ea9`.
The only excerpt conflict was regex formatting and the shifted end of
the excerpt. Claude found no blocker in that text. Checked the shadow
question against the bundled source in [S8-432](poll-spans.md).
The descendant combinator walks parentElementOrShadowHostInContext,
and _queryCSS visits light DOM before open roots. Keep the matches
guard against an inconsistent querySelector. Still to exercise in a
browser are changed DOM methods, slots, closed roots and the cost of a
miss across many hosts. Fingerprints are diagnostics only.

## Executed from D:/Projects/testence-s873

Ruff checked formatting and lint on 514 files and the lab. Mypy passed
on 155 + 4 after the fixes. Node parsed the direct selector, SHA-256
`fa020b06b4322fa55481e58c8e52946997ba726cd5864f248743691e5834a09f`.
No fresh pytest or Chromium ID, speed claim, observed live failure or
verified assurance. Background jobs of this kind are disabled here.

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
import ast,statistics,math,re
sys.path.insert(0,str(Path("src").resolve()))
from poll_context import ARCHIVES,history
from testence.engine import outcome_snapshot as s
from testence.engine.playwright_wait import simple_css_syntax
runs,baseline=history(suite,z)
def classify(t):
    if not t.startswith("css="):return "other"
    value=ast.literal_eval(t[4:])
    if simple_css_syntax(value):return "simple"
    if s._LIST.fullmatch(value):return "row-field" if s._LIST.fullmatch(value)[3] else "row"
    if ":has(" in value:return "other-has"
    if ">" in value:return "direct-child"
    return "descendant"
groups=collections.defaultdict(list)
sizes=collections.defaultdict(list)
for key,run in zip(ARCHIVES,runs,strict=True):
    events=list(map(json.loads,(suite/'runs'/key/'run.jsonl').open('rb')))
    checks={(e['proof_id'],e['step']):e for e in events if e['kind']=='step.end' and e['status']=='ok' and (e.get('operation') or {}).get('method')=='expect_text'}
    bound=[e for e in events if e['kind']=='assertion' and (e.get('proof_id'),e.get('step')) in checks]
    assert len({(e['proof_id'],e['step']) for e in bound})==len(bound)==len(checks)==475
    for e in bound:
        end=checks[e["proof_id"],e["step"]]
        index=(end['case_id'],end['variant_id'],end['step'])
        item=run[index]
        assert item.seq==end["seq"] and e["expected"]["exact"] is True
        t=e["expected"]["target"]
        family=classify(t)
        groups[family].append(item)
        if family!="other":
            shape=re.sub(r'"[^"]*"','"..."',ast.literal_eval(t[4:]))
            sizes[shape].append(item)
for family,items in groups.items():
    fast=[i.send_ns/1e6 for i in items if i.calls==1]
    count=len(fast)
    print(family,len(items),count,round(sum(i.send_ns for i in items)/1e6,2),round(sum(fast),2),round(statistics.median(fast),2) if fast else None,round(sorted(fast)[math.ceil(.95*count)-1],2) if fast else None)
for shape in ['.banquet-summary .banquet-total dd','section:has(>h2:text-is("...")) .banquet-row > span','.serving-metrics > span:first-child strong']:
    items=sizes[shape]
    print(shape,len(items),sum(i.calls>1 for i in items),round(sum(i.send_ns for i in items)/1e6,3),round(sum(i.send_ns for i in items if i.calls>1)/1e6,3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import re,ast,statistics
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine import playwright_wait as w
from testence.evidence import read_serial_ledger
pattern=w._DESCENDANT_CSS
ref=None
for tag in "klno":
    prefix="s8295-ch"+tag
    name=prefix+"-pairedcss"
    events=list(read_serial_ledger(suite/"runs"/name))
    fp=json.loads((z/prefix/name/"fingerprints-cost.json").read_bytes())
    by_seq={r["seq"]:r for r in fp["rows"]}
    assert len(by_seq)==len(fp["rows"])==2432 and fp['unmatched']==0
    assert {e["seq"] for e in events if e["kind"]=="step.end" and e["status"]=="ok"}==by_seq.keys()
    targets={(e['proof_id'],e['step']):e.get('target') or '' for e in events if e['kind']=='step.start'}
    groups=collections.defaultdict(list)
    bound=[]
    for e in events:
        if e['kind']!='step.end' or e['status']!='ok':continue
        row=by_seq[e['seq']]
        t=targets[e['proof_id'],e['step']]
        if not t.startswith("css=") or ' within=' in t or ' nth=' in t:continue
        css=ast.literal_eval(t[4:])
        if not pattern.fullmatch(css):continue
        assert row['selector']=='css' and not row['scoped'] and not row['snapshot'] and row['ns']>=row['read']>0
        bound.append((e['case_id'],e['step'],css))
        groups[(css.count(' '),(e.get('operation') or {}).get('method'))].append(row)
    if ref is None:ref=bound
    assert bound==ref
    print(tag,len(bound),len(set(k[-1] for k in bound)),round(sum(r['read'] for rows in groups.values() for r in rows)/1e6,3))
    for kind,rows in groups.items():
        print(tag,kind,len(rows),sum(r['present'] for r in rows),round(sum(r['read'] for r in rows)/1e6,3),round(statistics.median(r['read'] for r in rows)/1e6,3))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import subprocess,hashlib
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine.playwright_cdp import PlaywrightCdpEngine
js=PlaywrightCdpEngine._DIRECT_FINGERPRINT
subprocess.run(["node","--check","-"],input=js.encode(),check=True)
print(hashlib.sha256(js.encode()).hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/engine/playwright_cdp.py','tests/test_fingerprint_reuse.py','src/testence/engine/playwright_wait.py',"$p/descendant_cost.py")
& .venv/Scripts/ruff.exe format --no-cache @files
if($LASTEXITCODE){throw 'format'}
& .venv/Scripts/ruff.exe check --no-cache @files
if($LASTEXITCODE){throw 'ruff'}
git diff --check
if($LASTEXITCODE){throw 'diff'}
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

## Next serial proof on a lab host

Inspect controls.log before benchmarking. Keep both orderings and report
any regression on short lists. Repeat compatibility checks separately on
other bindings. Retain the full [integration checks](../../../../CONTRIBUTING.md).
For the separate high-cost text waits, next distinguish renderer work
from time spent waiting for content after a click.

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
$out="$z/s431-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_fingerprint_reuse.py tests/test_nested_row_fingerprint.py tests/test_fingerprint_diagnostics.py tests/test_failure_diagnostics.py tests/test_collection_text.py tests/test_expect_text.py tests/test_outcome_snapshot.py tests/test_playwright_wait.py tests/test_release_corpus.py tests/test_documentation.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    foreach($order in 'forward','reverse'){
        $argsForRun=@("$out/$order.json")
        if($order -eq 'reverse'){$argsForRun+='--reverse'}
        & $tv -B "$p/descendant_cost.py" @argsForRun *> "$out/$order.log"
        if($LASTEXITCODE){throw $order}
        $r=Get-Content "$out/$order.json" -Raw|ConvertFrom-Json
        if($r.results.Count -ne 6 -or $r.reverse -ne ($order -eq 'reverse')){throw 'matrix'}
        foreach($row in $r.results){
            if($row.samples_ns.Count -ne 12){throw 'pairs'}
            foreach($pair in $row.samples_ns){
                if($pair.direct.Count -ne 20 -or $pair.scan.Count -ne 20){throw 'samples'}
            }
        }
        $r.results|Select-Object shape,size,paired_p50_saving_pct,paired_p95_saving_pct
    }
} finally {
    $env:PYTHONPATH=$prev
    $lock.Dispose()
}
```
