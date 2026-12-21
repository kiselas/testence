# S8-146 · Finding one report and following it across a refresh

Testence `5e130b5f53df661a87f9928a0e54ee84068f41f2`, Windows 11 build
26300, CPython 3.13.11, Playwright 1.62.0, headless Chromium 151.0.7922.34.
The structure and baseline selectors follow CORE-266 at NextDish
`105681f7d0de7f1d502ac613d685366e0a273570`, in
`frontend/src/views/training/TrainingAnalytics.vue` and
`tests_e2e/testence/test_academy_reports.py`. All records, timings and
the Refresh control are synthetic. No change to the framework runtime,
app, accepted plan, independent checks or existing tests.

## Protocol

[rows.py](rows.py) uses a history list inside one of two columns. The
other column contains an identical label. All other history items have
a similar label with a suffix. Three ways of locating the same targets
are compared in each triplet.

* **combined** queries the heading or status under
  `li:has(strong:text-is("#42 · XLSX"))` in the history column.
* **within** scopes those fields to a Target with the same row selector.
* **heading** finds the exact heading in the same column then chains
  `>> xpath=ancestor::li[1]`. The nearest list item is selected per match.
  A matching second report still yields a second row.

C/D time two exact rendered-text assertions against the ready row.
[Row actions](row_actions.py) G/H time eight public DSL steps with
the evidence writer. The steps check row visibility, heading and Pending,
click Refresh by role with normal actionability, wait for Ready, check
the row and status independently of their state, and recheck the heading.
The stand replaces and moves the row after a nominal 350 ms. Each trial
checks a single click on the chosen row, detachment of the original,
the replacement position, step results and all six bound UI assertions
after writer close. Setup, CDP metrics requests, writer creation and
close, ledger validation and stand postconditions are outside the wall
timer. Temporary ledgers are discarded. No pytest, backend or assurance
decision is simulated.

Each pair uses fresh processes in sequence, size order and treatment
order reversed in the second process. First, middle and last positions
rotate with treatment order. In C/D the arms share a prepared page per
triplet. In G/H each starts with identical fresh markup. Task time is
the page main thread's CDP `TaskDuration` delta with `threadTicks`.
It excludes Python, the driver and other browser threads.

## Results

Wall milliseconds summed across both directions. Savings, faster pairs
and task milliseconds compare heading with combined. Each row represents
48 triplets for reads or 18 for actions.

| Probe | Rows | Combined | Within | Heading | Saved | Faster | Task ms before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reads | 1 | 450.66 | 470.94 | 476.68 | −5.78% | 17/48 | 117.41 → 129.24 |
| Reads | 50 | 602.99 | 580.58 | 527.81 | 12.47% | 35/48 | 246.41 → 183.17 |
| Reads | 1000 | 10059.93 | 9246.91 | 1664.84 | 83.45% | 48/48 | 9523.93 → 1177.02 |
| Actions | 1 | 8458.66 | 8234.26 | 8412.77 | 0.54% | 9/18 | 1048.60 → 1095.84 |
| Actions | 50 | 8463.16 | 8699.50 | 8489.69 | −0.31% | 7/18 | 1912.99 → 1450.92 |
| Actions | 1000 | 18701.81 | 18313.29 | 9631.78 | 48.50% | 18/18 | 14878.09 → 4403.42 |

At 1000 rows the mean action sequence went from 1039 to 535 ms.
Main-thread work fell by 70.40%. Within alone saved 8.08% on reads
and 2.08% on actions, but the action result reversed direction in H.
There is no consistent small-list wall time benefit. Use the
[authoring recipe](../../../en/ui-quality.md) only after confirming
structure and cost. No automatic rewriting. No extrapolation to the
six-hour suite or to real NextDish report sizes.

## Falsification and handoff

A stopped in page setup with `chosen.querySelector is not a function`
because a local markup string masked the fixture node. C/D use a renamed
variable. All strategies checked DOM identity and reordering and rejected
Pending, hidden text, similar heading, removal with a decoy in the other
column, duplicate matching row and duplicate matching status.

E stopped at the first duplicate-row control for combined. The old row
still showed Pending and the new one showed Ready. **The bound ready
assertion passed.** Playwright checks strictness after narrowing by
expected text. F never started. G/H retain that control and require two
additional bound checks on unfiltered targets for every strategy.
All 162 timed workflows and 18 negative controls passed their respective
checks. Each control stopped after one click.

| Mutation | Last step | Claim and assertion | Outcome |
| --- | --- | --- | --- |
| Neighbor changes, target stays Pending | s5 | state / ready | failed |
| Two report rows with different states | s6 | identity / one-row | inconclusive |
| Two different status fields in one row | s7 | state / one-state | inconclusive |

The remaining bindings are identity/before, state/pending and identity/after.
Ambiguous targets stop execution without assigning product blame.
Separate reads cannot prove simultaneous uniqueness. S8-147 should test
whether an explicit single-target text check can reject both conflicting
states at observation time while retaining intentional searches across
collections. Include a row with no status, hidden duplicate, frame scope,
replaced row, trace mode, exact deadline and cost on small and large lists.

## Reproduce

Use fresh output names. Raw JSONL files contain timing, size, order and
position only. A and E are historical setup and counterexample logs.
[The summary](row_summary.py) rejects missing, mismatched and repeated
samples. Last completed action run H. For the unchanged runtime see the
[full checks](early.md). Formatting and lint passed for 430 files,
mypy for 136 source files and all 14 documentation checks passed in 0.20 s.

```powershell
$z='D:/Projects/testence-s873/outputs/s8143-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync python "$d/rows.py" "$z/rows-c.jsonl" *> "$z/rows-c.log"
uv run --no-sync python "$d/rows.py" "$z/rows-d.jsonl" --reverse *> "$z/rows-d.log"
uv run --no-sync python "$d/row_actions.py" "$z/rows-g.jsonl" *> "$z/rows-g.log"
uv run --no-sync python "$d/row_actions.py" "$z/rows-h.jsonl" --reverse *> "$z/rows-h.log"
uv run --no-sync python "$d/row_summary.py" "$z" *> "$z/summary146.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc146" --tb=short *> "$z/doc146.log"
```
