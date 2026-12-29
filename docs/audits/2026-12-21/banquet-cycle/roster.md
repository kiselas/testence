# S8-175 and S8-176 · Guest lists in an immutable print version

21 December 2026. Windows 11, Python 3.13.11, Playwright 1.62.0, Node
22.22.0, headless Chromium. One case at a time with a separate browser
for the organizer. NextDish application `04f436f9`, local tests
`codex/nextdish-testence-local` at `c1e26246`. Testence `474bf46` plus
the audit files in this directory.

## CORE-465

NextDish `tests_e2e/testence/specs/banquet-roster.md` declares
`banquets.ru.core-465`, 102 required assertions including 81 UI.
Digest `sha256:fd8d6272a20cca71842d6b468a87b54667c451b1b4712493552ebba6aa23782d`.
The case in `test_banquet_template.py` uses `banquet_roster.py` and
the expectations in `stand/banquet_roster.py`. The user actions run
in the editor and print UI. Multiline fill supplies whitespace and
empty lines. This does not exercise the OS clipboard or Ctrl+V.

| Revision | Expected state |
| ---: | --- |
| 11 | Six saved lists. Preserve a duplicate in the second and partial lists. Reload and reject an excess name without sending a command. |
| 12 | Fix a single version from 11. Fresh print response and all six visible lists match the original. |
| 14 | Reopen and change the second name at the first table. |
| 15 | The organizer reorders and adds a name at the sixth table. A live update reaches the manager. Both browsers read the original version again. |

Every independent database comparison expects 40 seats, three menu lines,
16 allocations and 16770 ₽. Compare the full immutable snapshot again
after revocation. Check QR, invite membership, cleanup and disclosure
guards on the live stand.

The [local rehearsal](rehearsal.md) now supports replacing a connection
after reload. `stand/probe_isolation.py` delegates to the fixture connector.
`stand/probe_roster.py` supplies synthetic HTTP and WebSocket responses,
including a local invitation. The organizer enters the editor directly.
The probe cannot establish login, QR validity, guest access, real-time
delivery by the service, database contents, revocation or live assurance.
Entry through the manager list uses widths 1280 and 390. The editing
workspace then uses 1280×844 and the touch organizer uses 390×844.

The original reused invitation rule referenced a missing predecessor
from CORE-459. Validation refused it. It now follows the new case's
own base amount. Initial rehearsal in `probe465-a.log` took 13.002 s.
The [action audit](back.md) found an unbound final close at event 512
in both copies (`missing175.log`). Require the dialog to close, then
open the last table again and verify the working name. All 77 eligible
clicks and fills are now required (`missing175b.log`). Each of seven
roster saves affects only its own saved count and names. The indexed
and full refusal checks agree on every affected ID across both entries.
The four earlier cases still agree on 206 refusals (`sensitivity175reg.log`).
These cover successful DSL click and fill dispatches in synthetic traces,
excluding selects, native interactions and setup outside the probe.

## S8-175 · Reading the six printed lists

`probe465-b.log` recorded 13.850 s including build, both entry widths
and eight control faults per journey. Detect an altered final name,
transparent text, an invisible duplicate and a clipped name in print.
On the phone detect an extra-wide textarea, transparent field text,
hidden count and clipped hint. Restore each fixture and require the
original reading. The form must fit before and after multiline input.

[roster.py](roster.py) verifies the same six sheets after a shared count
check. Compare six Playwright locator evaluations with one evaluation
of the full set. Use identical JavaScript for title, accessible name,
count, ordered names, remaining seats and visibility. Read a clean list,
a substituted final name and a hidden final name. Perform ABBA batches
of 12 reads per method per entry and fault state. Require exact agreement
on every sample and recovery after each state. Never reuse values across
actions. Two new processes recorded the following times in seconds.

| Receipt | Six calls | One call | Reduction |
| --- | ---: | ---: | ---: |
| `roster175.log` | 1.64370 | 0.35800 | 78.22% |
| `roster175b.log` | 1.57195 | 0.34315 | 78.17% |
| 288 readings per side | 3.21565 | 0.70115 | 78.20% |

This measures the reading alone. Launch, navigation, user actions, the
shared wait, setup and server time are outside it.

## S8-176 · Reusable ordered visits

[roster_fields.py](roster_fields.py) emits an explicit, reviewable JSON
fragment from a separate ordered set of six initial visits and one edit.
It takes no UI or runtime inputs. [check_roster_fields.py](check_roster_fields.py)
pins the full plan digest and validates it, then compares the standalone
fragment with the corresponding ordered assertions and rules. The two
JSON strings after identical formatting must match exactly. The source
is 91 lines including its emitter. The expanded fragment is 748 lines
with 41 assertions and 41 UI rules (`fields176.log`). Expansion alone
averaged 0.0408 ms over 500 iterations. Line counts measure repetition,
not time saved by authors. The full scenario stays in NextDish.

The generator or the comparison rejected 14 alterations, including a
missing edit or table, duplicate key, lost duplicate name, a predecessor
from a different step or scenario, wrong table, lost prior value,
unchanged edit, API substitution, optional result, removed action,
swapped child selector and absent assertion ID. The generator alone
cannot identify all valid-looking changes. Keep the independent review
and digest check. This prototype does not add a new public plan format.

## Reproduction

Use [the environment and variables](author.md) from the NextDish suite.
Allocate new temporary paths on repetition. Keep all raw logs local.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv testence plan validate specs/banquet-roster.md --json
uv run --no-project --python $tv python -m stand.probe_roster
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/roster.py',run_name='__main__')" *> "$z/roster175.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/roster.py',run_name='__main__')" *> "$z/roster175b.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/sensitivity.py',run_name='__main__')" *> "$z/sensitivity175reg.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/check_roster_fields.py',run_name='__main__')" *> "$z/fields176.log"
uv run --no-project --python $tv python registry.py --write; if($LASTEXITCODE){throw "registry"}
uv run --no-project --python $tv python registry.py; if($LASTEXITCODE){throw 'registry'}
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-175 --tb=short *> "$z/harness-175.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-175 *> "$z/collect175.log"
uv @prefix python -c "from stand.readiness_scope import validate; from testence.config import Settings;from pathlib import Path; s=Settings.load(Path.cwd());validate(s.base_url,tuple(s.extra['readiness']['checks']))"
if($LASTEXITCODE){throw 'readiness scope'}
uv @prefix testence plan prepare specs/banquet-roster.md --http-workers 2 --json > "$z/roster-175-prepare.json"
```

The first isolated harness import selected a same-named fixture module.
Use explicit imports from the stand package. The 34 new checks passed
in 0.19 s (`harness-175unitb.log`). The whole group above passed 1028
in 7.51 s (`harness-175.log`). Collected 145 in 5.04 s (`collect175.log`).
Validation passed (`roster-validate.json`). Preparation returned exit 3
in 22.490 s with 26 checks and one scenario blocker, login. The fixture
check passed (`roster-175-prepare.json`). No live execution followed.

From Testence, repeat the [format, lint and mypy commands](listeners.md).
Ruff passed on 444 files and mypy passed on 136. The updated PowerShell
script parsed without errors. The documentation run
`uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc176" --tb=short`
passed 14 tests in 0.23 s (`doc176.log`). The separate kitchen database
audit is a post-replay command and is outside the unit group.

## Pending live proof

Docker was unavailable after failed setup 257. Last live run 256 was
unrelated. After CORE-463 use free IDs, check the review and cleanup
on every run and compare the control. Only `again.print` should
change. Verify fresh recovery.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-282 -Cases roster -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-282 specs/banquet-roster.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-282 roster
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-283 -Cases roster -Reuse 0 -Reads 1 -Control roster-last-name
uv run --no-project --python $app python -m stand.banquet_residue nd058-283 roster
uv run --no-project --python $tv python stand/compare.py runs/nd058-282 runs/nd058-283 --control-delta roster-last-name
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-284 -Cases roster -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-284 roster
```
