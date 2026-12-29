# S8-100 · What a role click costs

Measured 2026-12-21 on Windows, Testence `66d9969` (same runtime tree as
the first sample), CPython 3.13.11, Playwright 1.62.0, headless Chromium
channel, free debug port. The [probe](profile_click.py) is opt-in and
only times its own synchronous process. It never changes a production
locator, timeout, actionability check, recording policy or browser engine.

## Findings

In the two [NextDish recordings](../assertion-comparison/README.md)
the [field check](field_mix.py) joined each click start to the end by
project, case, variant, attempt, proof, worker and step. All were successful
leaf clicks without declared weakenings. These are aggregate step durations.
The target category is the first selector kind in the recorded description.
There is no document identity to distinguish first and later snapshots.

| Recording | Clicks | Total ms | Role clicks | Role ms | CSS clicks | Label clicks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nd058-214 | 1044 | 75447.6 | 789 | 52081.1 | 254 | 1 |
| nd058-212 | 1040 | 75464.8 | 787 | 51900.8 | 252 | 1 |

The synthetic experiment isolates one role button with exact accessible
name `Open dishes`. Each sample starts on a newly opened local HTML file
with a visible `Waiting` state. A real click must change the state to
`Dishes open` in the same document or after navigation. The third arm
reads the original button's fingerprint before clicking in the same
document. Its class must change from `before` to `after`. Every arm reads
a fresh post-click fingerprint. All successful arms must agree on it,
on the recorded operation and on the bound UI result. Claim `dishes`,
assertion `state`. These isolated step traces do not carry a full product
plan or a verified replay verdict.

The installed Playwright Python locator sends `evalOnSelectorAll` to
the driver. In the installed `driver/package/lib/coreBundle.js` the
selector query uses the document's main world, then evaluates the
expression on the returned array handle. Context initialization is a
possible reason for the first-read cost. This experiment measures the
whole call and cannot attribute the difference to a particular internal
function.

## 32 pairs per arm

One warm-up pair per scenario was excluded. Scenario order rotates.
The probe reverses the order of plain and instrumented clicks every
two rounds. Measurements below are median / nearest-rank p95 in ms.
The first two rows use **plain** calls. Remaining rows use instrumentation
on the click only. Locator construction is Python-side. In-page matching,
auto-waiting and any navigation inside Playwright are part of `Locator.click`.
Fingerprint includes its nested locator construction. The write interval
covers both event emissions. Quantiles of individual phases do not add.

| Interval | Same document | After prior read | Navigation |
| --- | ---: | ---: | ---: |
| Plain click | 49.297 / 76.027 | 37.969 / 52.088 | 68.373 / 99.718 |
| Plain through visible check | 58.171 / 88.647 | 47.535 / 62.925 | 94.800 / 144.673 |
| Build locator | 0.026 / 0.038 | 0.030 / 0.041 | 0.027 / 0.044 |
| Locator.click | 28.537 / 44.940 | 35.555 / 48.764 | 43.341 / 68.456 |
| Post-click fingerprint | 20.164 / 30.533 | 3.747 / 5.185 | 21.447 / 33.789 |
| Write events | 0.674 / 0.966 | 0.837 / 1.235 | 0.682 / 1.076 |
| Remaining click work | 0.125 / 0.177 | 0.141 / 0.194 | 0.140 / 0.285 |
| Instrumented click | 47.653 / 73.523 | 41.355 / 54.333 | 66.748 / 101.503 |
| Instrumented through visible check | 56.667 / 86.458 | 51.848 / 66.836 | 100.595 / 147.184 |

The fingerprint accounted for 41.44%, 9.45% and 32.29% of summed
instrumented click durations respectively. Median paired differences
(instrumented minus plain) through the check were −0.298, −0.416 and
−2.942 ms. The preliminary two-arm series `click-100a` gave −0.919
and +0.554 ms on the local and navigation arms. These variations cannot
establish an instrumentation speed benefit. Hook installation precedes
the clock. Removal is included in the through-result interval.

**Reject an extra pre-read.** The added read cost 18.754 / 29.682 ms
without hooks. Including it raised the median through the check from
58.171 to 68.211 ms (p95 88.576 ms in the pre-read arm). No pre-read
was added to Testence. Do not extrapolate a per-document cost to all
789 clicks. Next measure where a real scenario already needs a role
observation, grouping by document lifetime. Keep a fresh fingerprint
and the exact visible result. Reject gains that move work before the clock.

## Controls and reproduction

Run `click-100b` validated 208 samples, including six warm-ups and ten
controls. An overlay must intercept events, a disabled button must be
reported as unavailable, a moving one as unstable. The removed button
must first be visible, then absent, then time out. Two matching buttons
must cause a strictness violation. All five must leave the visible state
unchanged with and without profiling. The first run `click-100a` had
142 samples without the prior-read arm. Run the current script with a
fresh directory for every repetition. The standalone script sets the
engine to headless and allocates its own port.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$runs='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs'
uv run --no-sync python docs/audits/2026-12-20/click-phases/profile_click.py "$z/click-100b" --pairs 32 *> "$z/click-100b.log"
uv run --no-sync python docs/audits/2026-12-20/click-phases/field_mix.py "$runs/nd058-214" "$runs/nd058-212" *> "$z/click-mix100.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix docs/audits/2026-12-20/click-phases
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix docs/audits/2026-12-20/click-phases
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc138" --tb=short *> "$z/doc138.log"
```

Per-sample durations in ns are in `$z/click-100b/times.json`.
For each scenario sum `fingerprint` over measured, non-warm-up rows
and divide by the sum of `click` on those rows. The synthetic events
are in `$z/click-100b/steps/run.jsonl`. No raw traces are versioned.
Format and lint passed on 416 files, mypy on 136 files and documentation
checks on 14 tests. Full runtime regression is recorded in
[S8-138](../ledger-prefix/README.md).
