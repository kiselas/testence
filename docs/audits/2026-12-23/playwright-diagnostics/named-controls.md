# S8-430 · Rendered text in forms with named controls

Parent `c04266802d400f035e8904818b143873f011f3a3` on
`codex/outcome-scopes`. Windows, 2026-12-27. Python 3.13.11, Playwright
1.62.0, Node 22.22.0. No application, test plan, CI or release changes.

## Finding

Each of the six [archived NextDish runs](text-sync.md) at
`135437be8b459b826ef19cc776fbc177b5686580` contains 475 bound successful
exact text steps. Of these 469 have direct CSS descriptions without
a within clause. Ordinary text assertion code already builds the
target locator once. A later diagnostic is a separate observation.
The ledgers do not establish which control names were present in the DOM.

Code review identified a more consequential issue in the selector.
A control associated with a form can mask a traversal property. The old
walk could skip a transparent ancestor. Following a document property
named host could also return to a form already visited. These are
code-path findings, with no attributed NextDish incident.

## Change and controls

* `src/testence/engine/rendered_text.py` follows platform parent and slot
  getters, crosses only a real ShadowRoot and stops at the document.
  Child traversal and soft-wrap spelling use native getters as well.
  No new browser call, retry, cached result or change to matching policy.
* `tests/test_rendered_fragments.py` adds 27 cases. Fifteen exercise
  exact, substring and unique text through the engine. Twelve isolate
  child traversal and the collapsed-space control from Playwright's own
  text matching. The unrelated named host has zero opacity so a baseline
  regression terminates without an unbounded page loop.
* [text_layout.py](text_layout.py) adds `--named` against the parent.
  Three transparent examples must go from a match to no match. The
  unrelated host must go from no match to a match. Restore opacity and
  require success too. Compare timing on the same five positive shapes
  and require unchanged style, Range and spelling counters. The original
  [layout comparison](text-layout.md) remains available.

SwarmLift review 38 flagged named innerText and shadowRoot in the soft
wrap path. Protected both and included textContent. Made the real slot
a block for the opacity control. Kept strict duplicate rejection before
layout filtering. This change covers the Testence selector. It does not
extend visibility to a pixel-level claim about clipping, color, closed
roots or the viewport. Driver prefilters still need live controls.

## Executed from D:/Projects/testence-s873

All six archived ledgers had 7,149 events. Ruff passed on 514 files,
mypy on 155 + 3. Node parsed the selector, two standalone controls and
both metered and unmetered wrappers for three revisions. Candidate JS
SHA-256 `5fc25a005f7b3c25ed9b765d647305f53871cca7266448537f58d44f2427d680`.
No background pytest or Chromium on the primary laptop. No new run ID,
observed run failure, speed claim or verified assurance.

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
from poll_context import ARCHIVES
for key in ARCHIVES:
    events=list(map(json.loads,(suite/'runs'/key/'run.jsonl').open('rb')))
    checks={(e['proof_id'],e['step']):e for e in events if e['kind']=='step.end' and e['status']=='ok' and (e.get('operation') or {}).get('method')=='expect_text'}
    bound=[e for e in events if e['kind']=='assertion' and (e.get('proof_id'),e.get('step')) in checks]
    assert len({(e['proof_id'],e['step']) for e in bound})==len(bound)==len(checks)==475
    shapes=collections.Counter()
    for e in bound:
        exp=e['expected']
        target=exp['target']
        shapes[(target.startswith("css="), ' within=(' in target,exp.get('exact'))]+=1
    print(key,len(events),len(shapes),shapes.most_common(5))
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
@'
from pathlib import Path
import sys, json, collections
suite,z,p=map(Path,sys.argv[1:4])
sys.path.extend([str(p), str(suite)])
import ast,hashlib,subprocess
sys.path.insert(0,str(Path("src").resolve()))
from testence.engine.rendered_text import SELECTOR
tree=ast.parse(Path("tests/test_rendered_fragments.py").read_text(encoding="utf-8"))
scripts=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and type(n.value) is str and "__SELECTOR__" in n.value and "=>" in n.value]
assert len(scripts)==2
for script in [SELECTOR]+[s.replace("__SELECTOR__",SELECTOR.replace("document.createRange()", "collapsedRange()") if "collapsedRange()" in s else SELECTOR) for s in scripts]:
    subprocess.run(["node","--check","-"],input=script.encode(),check=True)
    print(hashlib.sha256(script.encode()).hexdigest())
import text_layout as t
for ref in (t.BASE,t.BEFORE_NAMED,None):
    src=Path(t.SOURCE).read_bytes() if not ref else subprocess.check_output(["git","show",ref+":"+t.SOURCE])
    js=t.selector(src)
    for code in (js,t.metered(js)):
        sample=t.SAMPLE.replace("__SELECTOR__",code)
        subprocess.run(["node","--check","-"],input=sample.encode(),check=True)
    print(ref,hashlib.sha256(js.encode()).hexdigest())
'@ | & $tv -B - $suite $z $p
if($LASTEXITCODE){throw 'archive'}
$files=@('src/testence/engine/rendered_text.py','tests/test_rendered_fragments.py',"$p/text_layout.py")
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

Inspect the first failing step in controls.log or regression.log. Preserve
each profile and order in its own file. Compare paired medians and p95 on
all shapes, reporting any regression. The previous full suite receipt
[precedes this candidate](reader-schedule.md). Also run the
[repository checks](../../../../CONTRIBUTING.md) before integration.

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
$out="$z/s430-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$lock=[IO.File]::Open("$z/serial-lab.lock","OpenOrCreate","ReadWrite","None")
$prev=$env:PYTHONPATH
try {
    $env:PYTHONPATH="$fw/src"
    & $tv -B -m pytest -q --testence-headless tests/test_rendered_fragments.py --basetemp="$out/controls" --tb=short *> "$out/controls.log"
    if($LASTEXITCODE){throw 'controls'}
    & $tv -B -m pytest -q --testence-headless tests/test_release_corpus.py tests/test_expect_text.py tests/test_text_wait_budget.py tests/test_collection_text.py tests/test_unique_text.py tests/test_ui_headings.py tests/test_ui_together.py tests/test_playwright_wait.py tests/test_state_budget.py tests/test_nested_row_fingerprint.py tests/test_documentation.py --basetemp="$out/regression" --tb=short *> "$out/regression.log"
    if($LASTEXITCODE){throw 'regression'}
    foreach($profile in 'named','original'){
        foreach($order in 'forward','reverse'){
            $dest="$out/$profile-$order"
            $options=@()
            if($profile -eq 'named'){$options+='--named'}
            if($order -eq 'reverse'){$options+='--reverse'}
            & $tv -B -u "$p/text_layout.py" "$dest.json" @options *> "$dest.log"
            if($LASTEXITCODE){throw $dest}
            $doc=Get-Content "$dest.json" -Raw|ConvertFrom-Json
            if($doc.sha256.candidate -ne '5fc25a005f7b3c25ed9b765d647305f53871cca7266448537f58d44f2427d680'){throw 'candidate drift'}
            foreach($key in 'one','two','gap','many','wrap'){
                if($doc.shapes.$key.pairs.Count -ne 12){throw "missing $key"}
            }
        }
    }
} finally {
    $env:PYTHONPATH=$prev
    $lock.Dispose()
}
```
