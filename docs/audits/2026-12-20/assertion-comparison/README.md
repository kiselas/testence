# S8-137 · Lost observations inside failed variants

Implemented on Testence `25fda1b` in `codex/outcome-scopes`. The two
[NextDish recordings](https://github.com/Kiselas-Co/ai_rest_gid/tree/105681f7/docs/testcases/runs)
use the local RU stand at app base `04f436f9`. The 134-case replay
nd058-214 was recorded at test revision `98a6dc8f` with Testence `fa896f7`.
The linked repository holds the receipts. The sanitized ledgers stay local.
Windows, CPython 3.13.11, pytest 9.1.1. All measurements are serial.

## Decision and controls

Use `inspect CURRENT --compare BASELINE` for diagnosis before interpreting
speed changes. Keep single-run inspection, assurance, UI review, negative
controls and release checks unchanged. Compare the first failed **bound
assertion** by claim and assertion ID. Worker event IDs locate each
observation. An earlier unbound exception or a caught action may need
separate trace review. Expected data is compared only as recorded after
sanitization. A shared omission cannot be inferred as a change.

| Baseline to current | Result |
| --- | --- |
| nd058-214 to nd058-212 | Both 26/134 failed. Required observations fell from 1798 to 1773. |
| nd058-212 to nd058-214 | Same 25 restored, independently matched by case, variant, claim, assertion and oracle. |
| Each of 212 and 214 to itself | No changes. The 212 summary still reports the shortfall. |
| nd058-203 to nd058-214 | 1 variant added, 12 test digests and 59 expectations changed. |
| nd058-210 to nd058-211 | Rejected the injected control. |

In `training-admin.ru.core-263`, variant `default`, claim
`training-admin.ru.core-263`, the first failure moved from
`training-admin.ru.core-263.keyboard` (controller:1432) to
`training-admin.ru.core-263.seed` (controller:1338) going from 214 to 212.
One outcome changed, 20 UI, 3 API and 2 custom checks were lost, and 59
recorded expectations changed across the suite. The [field check](field.py)
compares the **entire** missing set with the difference of raw assertion
events in the two single-attempt serial recordings. It never prints values.

The synthetic control in `tests/test_comparison.py` swaps early failure
between two variants across worker assignments, leaving a third unchanged
and total observed counts identical. Other controls cover reordered failures,
typed JSON, optional observations, status changes, declaration and source
changes, relabelled UI proof, duplicate attempts and corrupted inputs.
An initial test exposed a violated attempt with only optional assertions.
The comparator now rejects that inventory. All 14 focused cases passed.

## Reproduction

Run in `D:/Projects/testence-s873`. The local output root is ignored.
Use new pytest temp paths on repeat runs.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$runs='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs'
$a="$runs/nd058-214"
$b="$runs/nd058-212"
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-sync testence inspect $b --compare $a --json > "$z/pair137.json"
uv run --no-sync testence inspect $b --compare $a > "$z/text137.log"
uv run --no-sync python docs/audits/2026-12-20/assertion-comparison/field.py $runs *> "$z/field-final137.log"
uv run --no-sync pytest -q tests/test_comparison.py -p no:cacheprovider --basetemp="$z/pytest-comp-$([guid]::NewGuid().ToString('N').Substring(0,6))" --tb=short *> "$z/target137.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-20/assertion-comparison
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-20/assertion-comparison
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-all137" --tb=short *> "$z/all137.log"
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex137" --tb=short *> "$z/ex137.log"
```

## Timing

Five alternating in-process pairs per series. Reading includes manifest
checks and reconciliation. Comparison includes both reads and compact JSON
encoding. CLI startup, output writes and browser execution are excluded.

| Series | Median read pair, ms | Median compare pair, ms |
| --- | ---: | ---: |
| Initial local script, `field137.log` | 1559.5 | 1584.6 |
| Checked-in script, `field-final137.log` | 1172.4 | 1148.3 |

Final comparison samples in ms were 1138.0, 1148.3, 1346.7, 1107.1,
1538.8. The spread exceeds the difference of medians. Use 2 s median
over five comparisons as a local investigation threshold for this pair.
No speedup claim.

## Stage profile and next experiment

[stages.py](stages.py) instruments the same comparison in a separate process,
subtracting nested calls. One warm-up and five samples gave the following
medians in ms. Medians need not sum to the median total.

| Exclusive stage | ms |
| --- | ---: |
| JSONL kernel, including string reuse | 632.5 |
| Attempt reconciliation and assurance | 142.3 |
| Read and adapt complete prefix, excluding kernel | 97.6 |
| Manifest checks | 57.1 |
| Assertion snapshot | 52.5 |
| Ledger merge and remaining reader work | 43.7 |
| Event validation | 35.1 |
| Remaining work including disposal, diff and serialization | 92.8 |
| **Whole comparison** | **1114.1** |

S8-138 will isolate the cost of pooling strings. Compare two series of nine
alternating pairs and record peak memory separately. Require exact event
equivalence, independent mutable fields, unchanged corruption handling
and all S8-137 controls before adopting a repeatable gain.

## Regression

Ruff format and lint passed. Mypy passed on 136 files. The full suite
passed 2377 tests in 1034.65 s. The existing parameter-ID canary emitted
one warning. Windows denied two link fixtures (1314). Two process-table
tests have platform guards. Headless examples passed 5 in 7.05 s with
one opt-in failure demo skipped. No new skips. Recheck the stage profile
and the five skip reasons with the same variables as above.

```powershell
uv run --no-sync python docs/audits/2026-12-20/assertion-comparison/stages.py $runs *> "$z/stages137.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-skip137" tests/test_export.py::test_pack_path_rejects_a_directory_link_that_escapes_the_run tests/test_metrics.py::test_ledger_reader_rejects_a_file_link_that_escapes_the_run tests/test_process_tree.py::test_a_reused_pid_is_not_killed tests/test_process_tree.py::test_descendants_lists_the_tree_below_a_pid examples/test_target_page.py::test_pack_assembly_demo --testence-headless *> "$z/skip137.log"
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-compare137-doc" --tb=short *> "$z/compare137-doc.log"
```
