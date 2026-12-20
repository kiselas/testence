# S8-127 · review multiple pinned UI plans against one run

## Proposal

A NextDish review with 58 plans currently calls `ui_plan_errors` 58
times on the same ledger. Each call rebuilds all proof groups. Each
scenario scans every collected test. Spend that work once per review,
keep each plan's answer separate and keep the original single-plan
interface. No change to evidence, CLI gates, plan requirements or
browser settings.

Group events by proof ID and tests by the pair of plan ID and case ID.
Preserve every variant, attempt, duplicate and original order in each
group. Scope both indexes to the function call. Avoid caching decisions
on the mutable run or across calls. An alternative of extracting a
partial ledger for each plan risks hiding duplicated or misplaced
evidence. The full ledger must remain visible to the validator.

## Acceptance

- Compare ordered messages against the original implementation, including
  six exact-text mismatches and 72 failed observations from nd058-173.
  Exercise missing, changed, repeated and foreign plans, interleaved cases,
  changed worker, mixed attempts and a missing independent API read.
- Run a second check on mutated input and reject contamination by the
  previous call. Verify a single pass over both input collections for
  a batch. Keep compatibility for installed runtimes without this entry
  point in the NextDish consumer.
- Measure both the review step and its contribution to the whole local
  report. Alternate the old and new implementations with the same plans
  and run. Report absolute times, including any regression on small runs.
  An improvement in this step is separate from application replay time.

## Result on 20 December 2026

Windows 11, CPython 3.13.11, local NextDish `4cb1bc53`, application
`04f436f9`, Testence `def0c97` vs the changes in this directory's
commit. The script restores the two historical plans from `1d300723`
in an ignored temporary directory. The private synthetic ledger
`nd058-173` has 14,324 events, 127 tests and 58 plans.

| Scope | Pairs | Original median, ms | Batch median, ms | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Policy only | 8 | 153.334 | 23.340 | 84.8% |
| Review of a loaded run | 8 | 164.994 | 53.148 | 67.8% |
| Review with ledger reads and validation | 8 | 1073.282 | 962.343 | 10.3% |
| First plan only, same ledger | 32 | 2.320 | 2.188 | 5.7% |

All ordered messages and complete review dictionaries matched on every
iteration. All 78 findings remained visible, including the six plan
discrepancies. The third row includes NextDish `stand.compare.read`,
`load_run`, `LoadedRun.from_events` and review. All rows exclude
interpreter startup, reading plans and writing JSON. They overlap and
must not be added together. The gain for the report was about 111 ms.
No browser replay speedup has been established.

In the first sample, before removing a second proof ID lookup, the
loaded review fell from 138.281 to 48.805 ms and the report from
1116.453 to 898.854 ms (four report pairs). For one plan the first
sample grew from 2.057 to 2.239 ms (eight pairs). The single-plan
ranges overlap in the second sample. Treat this as inconclusive on
a busy host. The direction for multiple plans held in both samples.

## Repeat with the same private fixture

From the NextDish `tests_e2e/testence` directory at the revision
above, use PowerShell 7, an editable Testence install and the local
paths in the NextDish README. Keep the fixture and logs out of git.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$l="$PWD/.local"
$env:TEMP="$l/tmp"
$env:TMP=$env:TEMP
git -C $fw show def0c97:src/testence/ui_policy.py > "$l/ui_policy_def0c97.py"
if ($LASTEXITCODE) {throw 'baseline'}
Get-Content "$fw/docs/audits/2026-12-20/ui-plan-batch/bench_review.py" -Raw |
    uv run --no-project --python $tv python - | Tee-Object -FilePath "$l/batch-review-183b.log"
```

Local timing logs are `.local/batch-review-183.log` and
`.local/batch-review-183b.log`. NextDish `nd058-184` also exercised
the new implementation live against eight current plans. All 193
required UI checks were bound and passed. The separate guest tab and
manager observations for CORE-449 are described in the
[engineering journal](../../../ru/nextdish-observations.md).

## Regression recipe

From Testence, use fresh temporary directories for each repeat.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync pytest -q tests/test_ui_policy.py tests/test_ui_action_windows.py tests/test_ui_transitions.py tests/test_ui_assertions.py -p no:cacheprovider --basetemp="$z/pytest-batch-first" --tb=short *> "$z/batch-first.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp="$z/pytest-batch-full" *> "$z/batch-full.log"
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/pytest-batch-examples" *> "$z/batch-examples.log"
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-batch-doc-final" --tb=short *> "$z/batch-doc-final.log"
```

The new tests initially failed collection on the missing batch entry
point. With it present, 69 focused checks passed in 32.07 s. The cases
include a second variant without the independent API read, a duplicated
start, wrong worker, relabelled observation, missing click and mutation
of a previously accepted run. One batch visits each collection once.

Ruff format and lint and mypy passed. The full suite recorded 2,360
passes, four skips and one warning in 1,131.29 s. The warning comes
from the deliberate parameter ID example in `test_secret_outside_values`.
Headless examples recorded five passes and one skip in 8.08 s. The
NextDish consumer at `688a5233` passed 687 local harness checks in 9.27 s
and collected 129 RU tests. This run exercised eight of them live.

Next measure time spent waiting for a heading after a rejected login
(S8-128). The current ledger records the mutation group at teardown,
so keep that separate from the 80.162 s spent in eight failed steps.
