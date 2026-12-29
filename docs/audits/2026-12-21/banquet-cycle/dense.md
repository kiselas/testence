# S8-171 · Measure every table in a single SVG read

21 December 2026. Windows 11, Python 3.13.11, Playwright 1.62.0, Node
22.22.0, headless Chromium, single worker. NextDish application `04f436f9`,
test branch `codex/nextdish-testence-local` at `6b6965ad`. Testence
`13b048a` with the [listener changes](listeners.md).

## Scope

NextDish `tests_e2e/testence/specs/banquet-dense.md` declares
`banquets.ru.core-462`, 33 mandatory assertions including 21 UI.
Digest `sha256:b2078b55a5452780f588434197ed8c14bf5424341b0136b2e051e56021be6df8`.
The case in `test_banquet_template.py` creates a template, document
and wedding seating plan through the interface. The independent
expectations in `banquet_dense.py` include 240 × 125 + 60 × 250 + 4 × 380
= 46520 ₽, a head table for two, fourteen tables for eight and one
for six, with distinct UUIDs. Check revision 2 and a single setup
receipt. After inspecting both screens, read PostgreSQL again and
require the same state.

`stand/probe_dense.py` shares the actual Vue journey from template
creation through document setup with [CORE-461](isolation.md). Synthetic
HTTP and WebSocket responses supply the plan. Desktop clicks open
the second table from the diagram. Touch input picks the last table
from the mobile list. Check the visible settings, selected table and
guest count. On each screen inspect all labels at 100%, 300% and after
reset. Verify both zoom axes and the 12 px enlarged text minimum from
`frontend/tests/banquets/ux.mjs`. Geometry is a bounding box test.
It cannot prove every glyph is legible or detect every overlay.

## Performance experiment

[dense.py](dense.py) compares two implementations within one browser
evaluation per sample. For each of 16 labels and 152 shapes the baseline
re-reads two bounding rectangles per pair. `stand/banquet_dense_map.py`
uses the rectangles already collected during visibility checks in the
same synchronous operation after fonts are ready. This removes 4864
redundant calls per reading. Neither version reuses state across readings.
The timer covers eight Playwright evaluations per batch, including
serialization. Each width and control state runs in ABBA order. Compare
the entire result on every read. A shifted label must collide with a
chair at table 16. Restore the label and require the original result.

| Width | Shift label | A repeated / single read (s) | B repeated / single read (s) |
| ---: | --- | ---: | ---: |
| 1280 | No | 0.26016 / 0.16930 | 0.22959 / 0.15754 |
| 1280 | Yes | 0.24237 / 0.16610 | 0.22890 / 0.13872 |
| 390 | No | 0.25426 / 0.13960 | 0.21885 / 0.13854 |
| 390 | Yes | 0.22080 / 0.12773 | 0.22962 / 0.15973 |

Series A saved 38.35%. Series B added two untimed count guards for
the 16 labels and 152 shapes and saved 34.45%. Total for 128 reads
per implementation fell from 1.88455 to 1.19726 s (36.47%). Keep this
as a local SVG measurement. Browser startup, setup, navigation,
independent reads and the rest of the test are outside the timer.

## Controls and receipts

Both widths reached all 21 UI bindings. Removing only the fourth
desktop zoom click from each event stream broke exactly
`desktop.zoom3`. Earlier clicks cannot stand in for the missing one.
At each width the probe also injected seven changes in isolation.
The last label overlapped a chair, the last table covered the first,
a label and a chair became invisible separately, the last label
shrank from a known large size to 1 px, its position moved outside
the diagram and its accessible name referred to another table.
All seven were detected with clean recovery. Synthetic checks do
not confirm live transport, persistence, authentication or cleanup.

Local receipts in `$z` include `dense-validate.json`, `probe462-i.log`
(8.021 s with build), `dense171.log` and `dense171b.log` (series A and B).
After sharing document creation the six CORE-461 trials in
`isolation169c.log` again caught both transient errors in 4.841,
4.911 and 4.740 s per pair. CORE-460 reached all 23 UI bindings per
width in 4.732 s (`probe460-171.log`). The 13 new checks passed in
0.21 s (`harness-171unit.log`). The harness group below passed 959 in
10.86 s (`harness-171.log`), 143 browser tests collected in 6.05 s
(`collect171.log`). Collection gives no live verdict.

The [Testence checks](listeners.md) passed for formatting and lint
across 436 files, with no mypy issues in 136 files. The PowerShell
parser accepted the updated `run.ps1`. From the Testence worktree
`uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc171" --tb=short`
passed 14 tests in 0.23 s (`doc171.log`).

## Reproduction

Use [the environment and variables](author.md) from the NextDish suite.
Allocate new temporary paths on repetition.

```powershell
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
uv run --no-project --python $tv testence plan validate specs/banquet-dense.md --json
uv run --no-project --python $tv python registry.py --write
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv python -m stand.probe_dense
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/dense.py',run_name='__main__')" *> "$z/dense171b.log"
uv run --no-project --python $tv python -c "import runpy,sys;sys.path.append('$audit');runpy.run_path('$audit/isolation.py',run_name='__main__')" *> "$z/isolation169c.log"
uv run --no-project --python $tv python -m stand.probe_first
$checks=@(Get-ChildItem -LiteralPath stand -Filter 'check_*.py' -File -Exclude 'check_kitchen.py'|Sort-Object Name|ForEach-Object {"stand/"+$_.Name})
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-171 --tb=short *> "$z/harness-171.log"
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$prefix=@("run","--no-project","--python",$tv)
uv @prefix python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-171 *> "$z/collect171.log"
```

## Pending live proof

Docker was unavailable after failed setup 257. Last live run 256 was
unrelated. After CORE-461 use free IDs, check the review and cleanup
on every run and compare the control. Only `desktop.initial` should
change. Verify fresh recovery.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-276 -Cases dense -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-276 specs/banquet-dense.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-276 dense
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-277 -Cases dense -Reuse 0 -Reads 1 -Control dense-label-collision
uv run --no-project --python $app python -m stand.banquet_residue nd058-277 dense
uv run --no-project --python $tv python stand/compare.py runs/nd058-276 runs/nd058-277 --control-delta dense-label-collision
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-278 -Cases dense -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-278 dense
```
