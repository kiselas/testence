# S8-148 · One selector query for matching text in a collection

Base `c2c4ee1`, Windows 11 build 26300, CPython 3.13.11, Playwright
1.62.0, single headless Chromium process tree per run, free debug port.
The [experiment](collection.py) compares ordinary engine text checks,
the shipped-in-branch [unique option](unique.md) and a prototype for
collection lookups. The ordinary runtime remains unchanged.

## Guard placement

* A unique address requires one match per declared scope before checking
  its text. A different status in a second matching row must stop the read.
* The prototype searches a collection and requires one result after
  filtering by expected content, before filtering by layout. Pending
  and Ready may coexist. Two Ready matches must stop the read, including
  a hidden second Ready. A visible box containing only hidden Ready text
  must time out. Controls cover exact and substring modes in both runs.
* The prototype currently raises the isolated selector's ambiguity error
  instead of Playwright's detailed strict mode error. Its timeout path
  has no production assertion translation or full diagnostics. Keep it
  out of the default path until those contracts and deadlines hold.

## Protocol

K and L are fresh serial processes with reversed size and arm order.
Each size includes 120 matched triplets using four seeded delay blocks
in each process. Per arm there are 32 ready reads, 48 updates scheduled
in the first 100 ms and 40 later updates scheduled before 400 ms. Rotate
the order within each triplet. Use the same `TARGET` and clock brackets as
[the early window experiment](early.md). Every read must observe the
chosen rendered cell after its update. The 1500 ms allowance, early
windows, visible text and exact matching are unchanged. CDP calibration
compares idle and busy renderer counters. Maximum clock uncertainty
was 2.15 ms. The summary checks the full cartesian set, unique sample
keys and corresponding scheduled delays. This is a timed engine probe,
without the public DSL, pytest setup or a backend.

## Results

Summed wall time in ms. Percent savings refer to the ordinary path
within the same samples. Lag is the p95 time from the actual change
in Chromium to confirmation at the host.

| Rows | Ordinary | Unique | Saved | Collection prototype | Saved | p95 lag ordinary / unique / prototype |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 13539.80 | 13263.52 | 2.04% | 13276.67 | 1.94% | 35.77 / 35.10 / 34.40 |
| 50 | 13538.73 | 13312.77 | 1.67% | 13326.03 | 1.57% | 40.51 / 34.68 / 34.50 |
| 1000 | 24457.54 | 20601.29 | 15.77% | 20572.74 | 15.88% | 129.03 / 91.07 / 91.59 |

The 360 comparisons per arm sum to 51.54 s ordinary, 47.18 s unique
and 47.18 s for the prototype. Both save 8.46% in this particular mix.
For the prototype the two runs separately saved 8.85% and 8.08%.
Ready reads improved by 30.65–35.35%. Later updates on 50 rows saved
only 0.34%. Keep these observations separate from whole-suite results.

Main-thread task time on one row rose from 2456.4 to 2539.0 ms for
unique and 2551.8 ms for the prototype. On 1000 rows it fell from
21616.8 to 17899.8 and 17959.0 ms respectively. The number of measured
CSS lookups dropped from 714 to 584 and 593 on the large fixture.
Uptake depends on list size, arrival time and selector cost.

## Next proof

S8-149 should preserve strict ambiguity diagnostics, exact assertion
and timeout classification, tracing, replaced and ambiguous frame
paths, substring and Unicode behavior and stable long waits. Exercise
the oldest supported and current Playwright builds separately, and
test one-row CPU and the short-lived late pulse before any default
change. Retain all reviewed assertions. Do not select unique mode
merely for speed when a collection is intended.

Use a new output directory. Last run L completed all four blocks at
each size. Ignored timing records are `early-k.jsonl` and `early-l.jsonl`.
Ruff passed on 437 files, mypy on 136 source files and 14 documentation
tests passed in 0.43 s. The [full regression](unique.md) used the same runtime.

```powershell
$z='D:/Projects/testence-s873/outputs/s8147-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync python "$d/collection.py" "$z" *> "$z/k.log"
uv run --no-sync python "$d/collection.py" "$z" --reverse *> "$z/l.log"
uv run --no-sync python "$d/collection.py" "$z" --summary *> "$z/summary148.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc148" --tb=short *> "$z/doc148.log"
```
