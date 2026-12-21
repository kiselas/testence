# S8-163 · One touch can activate a different control

21 December 2026 on Windows 11, Python 3.13.11, Node 22.22.0,
Playwright 1.62.0, local headless Chromium at 390×844, RU, one worker.
NextDish app `04f436f9`, harness `codex/nextdish-testence-local` at
`d94d4564`, Testence `0f961ef`. The app and Testence browser engine
were unchanged. HTTP and WebSocket responses in the editor probe are
synthetic. The test uses genuine Chromium touch events.

## Failure on the mobile wedding plan

The first touch in CORE-458 selects table 2 at roughly (93, 423).
The underlying SVG receives pointerdown and opens an inspector.
At touchstart one dialog is already open. After touchend a trusted click
hits the newly displayed assign-dish button. The table name and three
course quantities are correct but a second dialog obscures the heading.
The first attempt to return to the plan correctly refused to touch a
covered button. The test now records the obstruction before dismissing
the unexpected form without saving. It does not repeat the selection.

A direct Playwright locator tap and the CDP path show the same failure.
The latest editor probe exits 1. All seven selections have a foreign
click, a covered heading and two open dialogs. In both CSS controls
only the additional swipe assertion fails. Removing the CSS restores
scrolling. Keep the two product outcomes separate even in a failing case.

The test checks the table menu before any dismissal. It compares all
counts and course names against independent integer examples. Table 2
has five pitchers, table 3 has four. Both list and map must indicate
selection. Button heights, overflow, the selected table in the form,
and a genuine vertical page scroll are separate requirements. The
scroll observer requires an empty aisle, available scroll range,
a stationary start, trusted touch events and an actual document scroll.
A scroll of the nested map alone is insufficient. Neither technique
certifies a physical phone or another viewport.

## Measuring fewer touchMove calls

[gestures.py](gestures.py) times a full synthetic browser journey in
a new context for each combination of role and injected CSS. One build,
driver and Chromium per invocation outside the timer. Every row below
contains four contexts. The script compares all fields to the baseline,
checks the blocked scroll delta separately and prints every failure.
Both invocations were sequential. The host load varied.

| Invocation | Moves | Four journeys, s | Four gestures, s | Two unblocked gestures, s |
| --- | ---: | ---: | ---: | ---: |
| 1 | 8 | 7.857 | 2.977 | 0.785 |
| 1 | 3 | 7.632 | 2.431 | 0.453 |
| 1 | 3 | 7.147 | 2.411 | 0.444 |
| 1 | 8 | 6.565 | 2.922 | 0.756 |
| 2 | 8 | 6.636 | 2.920 | 0.754 |
| 2 | 3 | 5.783 | 2.388 | 0.423 |
| 2 | 3 | 5.851 | 2.389 | 0.422 |
| 2 | 8 | 6.449 | 2.934 | 0.768 |

Over 32 journeys the two groups total 27.507 and 26.413 s, a 3.98%
saving. Individual pairs saved 2.86%, −8.87%, 12.85% and 9.27%.
The unblocked gestures fell from 3.063 to 1.742 s in aggregate (43.13%).
Including the 800 ms observation windows on blocked gestures, the
gesture totals were 11.753 and 9.619 s (18.16%). All 32 cases retained
the unexpected `map_open` failure. Only the 16 blocked cases also failed
`swipe`. Use three moves for this straight, unobstructed path. Keep
the coverage of both directions of table selection and of the real
scroll. Do not apply this sample count to freehand motion or dragging.

## Reproduction and follow-up

Use the [local environment and check list](author.md) in the NextDish
`tests_e2e/testence` directory. The first command is intentionally red
until the editor is fixed. Repeat the timed command in a fresh process.
The benchmark's successful exit checks equivalence and control detection.
The red editor probe is the product result.

```powershell
$env:PYTHONUTF8='1'
uv run --no-project --python $tv python -m stand.probe_selection
uv run --no-project --python $tv python -c "import runpy;runpy.run_path('$audit/gestures.py',run_name='__main__')"
uv run --no-project --python $tv python -m stand.probe_tabs
uv run --no-project --python $tv python -m stand.probe_conflict
uv run --no-project --python $tv python registry.py
uv run --no-project --python $tv testence plan validate specs/banquet-selection.md --json
uv run --no-project --python $tv python -m pytest --collect-only -p no:cacheprovider -q --basetemp=.local/tmp/nd058-collect-163
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider @checks -q --basetemp=.local/tmp/nd058-harness-163 --tb=short
```

Local Testence receipts under `outputs/s8155-20261221/` include
`probe458debug.log`, `probe458trace.log`, `probe458pw.log`,
`gestures163.log`, `gestures163b.log`, `probe458d.log` (11.02 s, exit 1),
`probe457c.log` (5.28 s), `probe456e.log` (3.83 s), `collect163.log`
(139 collected in 6.68 s), `harness-163.log` (882 passed in 10.96 s)
and `selection163-utf8-validate.json` (valid plan `banquets.ru.core-458`,
digest `sha256:df730773dd37ccb78345d6e5b84020cac161e2779875482ae8afeaa52f87b8e8`).

Docker still unavailable after 257. Last live run 256 was unrelated.
After the previous two cases run these commands on fresh IDs. Inspect
all 43 assertions including 18 UI bindings. Confirm the results on
`staff.map_open` and `guest.map_open` independently. Only `guest.swipe`
should change under the control. Check residue after every run.

```powershell
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-264 -Cases selection -Reuse 0 -Reads 1
uv run --no-project --python $tv python -m stand.review_ui runs/nd058-264 specs/banquet-selection.md
uv run --no-project --python $app python -m stand.banquet_residue nd058-264 selection
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-265 -Cases selection -Reuse 0 -Reads 1 -Control blocked-map-pan
uv run --no-project --python $app python -m stand.banquet_residue nd058-265 selection
uv run --no-project --python $tv python stand/compare.py runs/nd058-264 runs/nd058-265 --control-delta blocked-map-pan
& "$audit/run.ps1" -RunnerPython $tv -RunId nd058-266 -Cases selection -Reuse 0 -Reads 1
uv run --no-project --python $app python -m stand.banquet_residue nd058-266 selection
```
