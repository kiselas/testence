# S8-75. Explain exact text and the source of a failed comparison

Base `ebc4fc29aeeb528b2d238f46ce6b12740a88ed9e`, Windows 11 build 26300,
Python 3.13.11, pytest 9.1.1, Playwright 1.62.0, Chromium 151.0.7922.34.
All browser runs were serial. No release or CI configuration changes.

## Reproduction and limits

A local RU menu fixture exposed two misleading diagnoses. A price containing
U+00A0 failed exact comparison against U+0020, but its failure preview showed
the same string on both sides. Reading focus, a route or storage was labelled
as an API comparison even when the caller declared a custom check.

[Three regression cases](../../../../tests/test_diagnostic_sources.py)
failed before the fix. For the report case we also isolated the old
`UI and API agree` text after correcting the test to leave the initially
open report section open. The cases now cover U+00A0 and U+202F, successful
exact matches, failed bound assertions, legacy events, escaped reasons for
inconclusive results and a rendered report in Chromium.

- The single-match preview reuses the existing failure-time innerText read.
  It lists up to three non-ASCII whitespace positions in the first 80 code
  points, without adding raw page content. Multiple matches retain the old
  summary. This late observation may differ from an earlier screen.
- The ledger and HTML expose the declared source. Older records with no
  source remain unlabelled. A declaration alone cannot establish that the
  source was independent. Existing diff keys remain readable.
- No waits, locators, pass criteria, prices or stored expectations changed.

## Local checks

Ignored logs live under `outputs/s875-20261219/`. Use an unused directory
when repeating these commands. Each pytest invocation needs its own basetemp.

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$z="$PWD/outputs/s875-20261219"
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_diagnostic_sources.py tests/test_failure_diagnostics.py tests/test_report.py tests/test_expect_text.py tests/test_text_wait_budget.py tests/test_save_and_verify.py tests/test_expected_fields.py tests/test_expected_state.py tests/test_evidence.py tests/test_evidence_leaks.py --basetemp="$z/focused-tmp" --tb=short
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync python bench/spa_latency.py
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/examples-tmp"
uv run --no-sync pytest -q --basetemp="$z/full-tmp"
```

| Log | Result | Run under runs/ |
|---|---|---|
| red.log, red-html.log | 3 failed on base, isolated HTML failure confirmed | local test writers |
| green.log | 3 passed in 3.56 s | local test writers |
| focused.log | 146 passed in 53.93 s | r-20261219-153504-7f75c7 |
| format.log, lint.log, types.log | 395 formatted files, lint clean, 131 typed files clean | — |
| spa.log | 20 iterations, actions fill p50/p95 9.10/10.96 ms, fast fill 8.86/10.97 ms | diagnostic only |
| examples.log | 5 passed, 1 intentional example skipped in 8.49 s | r-20261219-153657-10995f |
| full.log | 2,147 passed, 4 skipped, 1 warning in 1,069.86 s | r-20261219-153706-41a8d4 |

The warning came from the synthetic parameter-ID exposure test in
`tests/test_secret_outside_values.py`. No new cases were skipped.

## External fixture check

Local app tests at `165a03e8`, application `04f436f9`. Run from the
fixture's Testence directory on its synthetic loopback stand with the
editable runner above. Use a fresh ID for a new run.

```powershell
uv run --no-project --python $tv testence run --project . --run-id nd058-024 -- test_cart.py::test_increase_twice test_public_menu.py::test_close_returns_focus test_bistro.py::test_cart_destination_and_placements test_cart.py::test_cart_persisted_by_slug test_public_menu.py::test_prices_on_cards --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-024 -q --tb=short --durations=4
uv run --no-project --python $tv testence inspect runs/nd058-024 --json
```

The run took 18.96 s. All five results matched the earlier run, with two
verified (CORE-153 and CORE-122), three violations and no integrity errors.
The `cart.ru.core-147.subtotal` failure identified U+00A0 at index 3 after
a 10,017 ms wait. `public-menu.ru.core-138.focus` and `cart.ru.core-158.path`
reported custom mismatches. Logs and ledgers remain local in the fixture's
`.local/nd058-024.log` and `runs/nd058-024/run.jsonl`. A product decision
on the price separator is still open.

## Performance follow-up

In the preceding 42-case fixture run `nd058-023`, five failed steps spent
50.12 s waiting. Four involved price spacing. Separately, summing the first
two top-level steps of 27 passing guest tests gave 19.81 s (median 740 ms).
This subset excludes authentication, session, blocked and throttled network
cases. The first two steps vary by test. Treat these numbers as a reason to
measure page startup directly. They do not predict savings for another suite.

## S8-76. Development server versus local preview

The same synthetic RU menu fixture at `93c30a62` (app `04f436f9`),
runner `2dc863b`. From the fixture checkout, with the local stand running,
use `pwsh -NoProfile -File tests_e2e/testence/stand/bench_menu.ps1 -RunnerPython $tv`.
Four consecutive blocks of development, preview, preview, development.
One Chromium, fresh context each time, 16 samples in all. Measure from
navigation to a visible seeded dish and zero counter, then accept cookies,
click add, check the counter, open the cart and check the exact line quantity.
Creation and teardown of the browser and context are outside the timer.

| Metric | Development median | Preview median |
|---|---:|---:|
| Open to dish and zero counter | 839.96 ms | 585.52 ms |
| Remaining cart actions | 367.06 ms | 346.04 ms |
| Whole guest flow | 1,207.02 ms | 924.34 ms |
| Browser requests observed by the end | 176 | 57 |
| Script requests | 162 | 32 |

All eight adjacent pairs favored preview for total duration. Paired savings
in ms were 55.11, 251.81, 192.04, 133.73, 272.62, 351.05, 262.72, 322.33.
The ratio of medians implies a 23.42% reduction. The sum fell by 18.96%.
The first preview startup was slower. Build time alone was 10.873 s, more
than the 1.841 s saved in eight pairs. At the observed mean difference the
build would take roughly 48 equivalent sequential cases to amortize, ignoring
preview startup cost. This is a local app serving effect. No estimate for a
production suite or additional workers follows from this sample.

**Diagnostic only, exit 1.** Each of the 16 samples reached the same UI
postconditions but reported a 404 for the loyalty module and three console
errors. The benchmark preserved the failure. Local files under the fixture's
`tests_e2e/testence/.local/menu-bb7737b4daef40a69a555e31a47019cb/` include
`build-time.txt`, `samples.json`, `bench.log` and `r-20261219-155633-9bb566/`.
Keep the current replay server until these errors are classified and the
full set of bound outcomes has been compared between modes.

The regular server verified the 375×812, 768×1024 and 1920×1080 layouts
in `nd058-025`. The control run `nd058-026` failed at
`public-menu.ru.core-139.layout`, recording 1,225 px of horizontal overflow
even though all expected items were present. To reproduce, add
`--control wide-menu` before the run separator and select
`'test_layout.py::test_menu_layout[375x812]'` with a fresh ID.
