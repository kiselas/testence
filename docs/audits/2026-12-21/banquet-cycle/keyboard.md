# S8-157 · Enter, focus and a five-digit quantity

The CORE-464 manager edits the quantity of one of three dishes at
1280, 390 and 320 CSS px. Clicking plus changes 80 to 81. After typing
10000 and pressing Enter the total must become 1,256,770 RUB. Reload,
read the rows and commands in a new transaction, restore the original
rule, then open a six-table seating diagram and its settings.

The Playwright engine in Testence `98a97e4` calls locator.focus then
page.keyboard.press. The DSL can express the intended target. A reviewed
UI action list only accepts click and fill. The step operation schema and
action index do not bind a key or verify the actual recipient. A custom
intent containing the word Enter is insufficient. A generic focus
callback can direct the key to a different form.

For this case use a temporary capture listener in the manager page.
Keep a reference to the original input and form while dispatching.
Require one trusted, unmodified Enter on the focused field with the
expected value and one trusted submission of its form. Record booleans
and event types only. Abort the listeners and dispose the handle after
the action. The checks are deliberately separate.

* The UI rule requires a fill on the expected field after the prior
  amount and a visible total on the same document. Check saved state
  explicitly, reload and read quantity and total again.
* The custom event check covers the actual recipient and submission.
  Local Chromium controls include omitted input dispatch, redirection
  on focus, a different field, wrong value, click instead of Enter,
  synthetic keydown, a modifier and double Enter.
* Independent reads check item identities, quantities, prices, modes,
  command sequence, no duplicate receipts, prefix stability and revision.
  Revisions 3, 6 and 9 contain 10000. Revisions 4, 7 and 10 restore 80.
  Revision 11 adds only the seating setup.
* The layout check compares the height, center and visible bounds of
  the two buttons and input, the inner space for five digits and the
  toolbar position before and during editing. Each width has its own
  result. Geometry and computed styles are estimates of readability.
  Device emulation and a real mobile keyboard are outside this case.

### Candidate for the framework

Only admit an explicit target and an allowlisted non-printable key to
a reviewed press operation. Keep unrestricted keyboard input out of
new metadata. Require the exact target, key, producer, built-in engine,
dispatch and observed recipient within one attempt and ordered action
window. Wrong focus, repeat, modifiers, hidden target, unrelated frame,
native wrapper or custom engine must fail to provide this proof.
Scope the disposable listener to the active document. If a navigation
destroys it, leave an explicit gap. Do not retry the key. Benchmark
the cost of recording the receiver separately. Preserve backward
compatibility for plans without reviewed keyboard actions.

### Measurements

[The isolated comparison](keyboard.py) resets focus before every
sample, checks actual keydown and submit recipients after each trial
and times dispatch only. A uses the two calls currently used in
Testence. B uses locator.press. An input handler deliberately moves
focus to the adjacent field for separate negative controls. The
NextDish probes use the application test directory as the working
directory.

```powershell
uv run --no-sync python docs/audits/2026-12-21/banquet-cycle/keyboard.py
Set-Location $s
uv run --no-project --python $tv python -m stand.probe_stepper
uv run --no-project --python $tv python stand/probe_theme.py
```

The revised CORE-455 plan accepts a separate print cover font per the
user decision. It still requires a readable title and 4.5:1 for table
numbers. Working headings must use loaded Inter. Historical observations
remain under [the original plan](README.md).

### Results on 21 December 2026

On Chromium 151.0.7922.34, Playwright 1.62.0, Windows 11, 80 measured
dispatches per method. Each row is 20 samples per method in ms.

| Order | A focus and keyboard | B locator.press |
| --- | ---: | ---: |
| AB | 190.104 | 154.122 |
| BA | 144.676 | 151.525 |
| BA | 160.094 | 145.974 |
| AB | 162.297 | 146.271 |

Mean 8.215 to 7.474 ms (−9.02%), median 7.954 to 7.399 ms and
p95 10.371 to 8.666 ms. B lost one pair. Both controls sent Enter
to the other form despite a normal Playwright return. Keep the existing
engine until dispatch and recipient checks can be evaluated together.

NextDish `bd9ced0c` over `ce3e6456`, same app and Testence environment
as the earlier audit. The original theme plan remains available at
`ce3e6456`. The two new plan digests are pinned in [follow.py](follow.py).
Validation worked offline. An early prepare while the base stand was
stopped was blocked. After restarting it every invocation passed both
readiness checks. The stand was shut down at 18:35 local time with
no remaining listeners and all three containers stopped.

| nd058 | Cases | pytest s | Passed | Failures beyond existing contrast |
| --- | --- | ---: | ---: | --- |
| 252 | 464 discovery | 56.88 | 78/81 | none |
| 253 | 455, 464 | 76.37 | 126/132 | none |
| 254 | 464 | 31.99 | 77/81 | s146 w320.layout, only typing.boxes[0].fits |
| 255 | 455 | 36.15 | 47/51 | s138 fields, only amount |
| 256 | 464, 455 | 44.97 | 126/132 | none |

All five runs returned 1 and reported violations. Both orders reached
89 UI checks, three API checks and 40 custom comparisons. Every UI check
passed and was bound. Compare 253 with 256 by case and mandatory ID.
In 464, s141, s144 and s147 failed only the number of the first table
at 1280, 390 and 320 px. In 455 s134, s135 and s136 failed only that
number. Both print headings passed the updated rule. The reversal
is a regression check under variable load. Do not interpret the time
difference as an ordering optimization. The independent residue audit
found all seven fixtures closed. 136 RU cases collected in 6.91 s.
No full 136-case application run. Keep screenshots from discovery
in ignored `$z/464.png` and `$z/464.txt` only. No capture in normal replay.

Use the [same stand and variables](README.md#commands-and-receipts)
and new run IDs for future measurements. The original argument sets,
offline checks and next proof follow.

```powershell
& $r -RunnerPython $tv -RunId nd058-252 -Cases stepper -Reuse 0 -Reads 1
& $r -RunnerPython $tv -RunId nd058-253 -Cases theme,stepper -Reuse 1 -Reads 1
& $r -RunnerPython $tv -RunId nd058-254 -Cases stepper -Reuse 1 -Reads 1 -Control clipped-banquet-quantity
& $r -RunnerPython $tv -RunId nd058-255 -Cases theme -Reuse 1 -Reads 1 -Control unreadable-serving-amount
& $r -RunnerPython $tv -RunId nd058-256 -Cases stepper,theme -Reuse 1 -Reads 1
uv run --no-project --python $tv python stand/compare.py runs/nd058-253 runs/nd058-254 --control-delta clipped-banquet-quantity > "$z/254-delta.json"
uv run --no-project --python $tv python stand/compare.py runs/nd058-253 runs/nd058-255 --control-delta unreadable-serving-amount > "$z/255-delta.json"
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-256 specs/banquet-theme.md specs/banquet-stepper.md > "$z/256-ui.json"
$app='D:/Projects/ai_rest_gid/.venv/Scripts/python.exe'
foreach($n in 252..256){
 [string[]]$cases = switch($n){252 {'stepper'} 254 {'stepper'} 255 {'theme'} default {'theme';'stepper'}}
 uv run --no-project --python $app python -m stand.banquet_residue "nd058-$n" @cases
 if($LASTEXITCODE){throw "fixture $n"}
}
Set-Location $root
uv run --no-sync python docs/audits/2026-12-21/banquet-cycle/follow.py 'D:/Projects/ai_rest_gid_nd058/tests_e2e/testence'
```

After a palette fix use a fresh paired replay and require 132 outcomes.
The historical reviewer verifies the defect on these exact revisions.
It is not a green acceptance gate for a corrected application.

### Testence regression

Full pytest passed 2489 checks in 1459.75 s. Four skips corresponded
to unavailable file and directory symlinks and two POSIX process tests
on Windows. One warning concerned a parameter named secret in a test ID.
The five examples passed in 11.93 s with the deliberate failure demo
skipped by default. Lint and type checks passed. Testence runtime and
tests were unchanged during this series.

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full155" --tb=short *> "$z/full155.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples155" --tb=short *> "$z/examples155.log"
uv run --no-sync pytest --collect-only -p no:cacheprovider -q --basetemp="$z/pytest-ids155" *> "$z/ids155.log"
```
