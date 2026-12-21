# S8-147 · Unambiguous text in a single observation

## Proposal

A history row and its status can have duplicates with conflicting
text. [S8-146](rows.md) reproduced a passing Ready observation in
this state. A later uniqueness check can see a different DOM.
Provide an opt-in `ex.expect_text(..., unique=True)` and allow a
reviewed `x-testence-ui` text rule to require it automatically.
Continue to support explicitly searching a collection by expected
text. Preserve the existing plan, step, claim and assertion identities.
No automatic edits to reviewed scenarios.

Acceptance requires live rejection of conflicting and identical fields,
another matching row without the field, hidden duplicates, hidden text,
ambiguous frames and partial identity matches. Preserve frame scope,
shadow DOM, exact and substring semantics, re-resolution after replacement,
trace mode and the original deadline. A pinned plan must reject ordinary
text evidence even if it matches the approved text. Compare the cost with
separate row and field checks on synthetic reports of 1, 50 and 1000 rows.
No extra browser round trip for a ready unique result.

## Initial implementation and controls

Base Testence `452c02b`, Windows 11 build 26300, CPython 3.13.11,
Playwright 1.62.0, local headless Chromium and an ephemeral CDP port.
`src/testence/engine/playwright_cdp.py` combines the ordinary text
filter, rendered-text selector and visibility filter with an `or_` arm
per target. Each arm starts from its original address before filtering
by the expected text. The second match invokes the isolated selector
in `rendered_text.py` and raises at that scope. A second node never
serves as evidence. All arms run in the same synchronous browser query.
This only concerns what each declared selector can match. Use separate
`within` targets for a row and field. A compound selector can hide a row
without a field, and a role can exclude a hidden element before counting.
A scope need not have its own visible box. Keep separate required
visibility checks and independent storage reads.

`dsl/steps.py` dispatches to the optional engine method only when
requested by the caller or the reviewed text rule. Engines without
the operation report unsupported capability. The operation stays
`Actions.expect_text`. Successful bound checks carry `unique: true`
in both expected and actual data. No flags are added to ordinary reads.
`assurance.py` validates the observed match, target and uniqueness.
`contracts/plan.py` and `ui_policy.py` validate the new rule and reject
ordinary text evidence for it during pinned review.

The initial red test stopped on the missing keyword. The earlier
[mixed-state control](rows.md) established the actual false positive.
`tests/test_unique_text.py` covers real Chromium with tracing on and off,
depth 0, 1 and 2, a missing field in the second row, transient page
updates, open shadow DOM, frame replacement and duplicate frame owners,
literal text containing selector syntax, hidden and transparent text,
substring mode, unsupported engines, nth and the exact clock boundary.
`tests/test_ui_action_windows.py` exercises two real saves in a synthetic
form. The plan requires a unique second observation. Explicitly requesting
`unique=False` cannot switch it off. Removing either flag, the observed
match or the observed target causes review to fail. The unmodified first
observation remains ordinary. No approved NextDish rule was changed.

## Measurement protocol

[unique.py](unique.py) imports the S8-146 page, actions and postconditions.
Each process checks a real role click, replacement, stale neighbor,
duplicate row and conflicting statuses. The race control removes the only
Ready copy between the text read and two guards. The original chosen
node stays Pending throughout. The ordinary arm must reproduce the missed
defect. The strict arm must stop on the text step itself.

Time ready reads with the writer enabled, without fixture creation or
ledger validation. Both arms perform the same three bound UI steps
(`state/ready`, `identity/one-row`, `state/one-state`). One arm uses
ordinary text and the other requests uniqueness. Preserve the same
heading, scope, position and status in each pair. The script times the
first read separately and all three together. Task time covers all three
steps on the renderer main thread using CDP thread ticks. Each order has
18 pairs per size and selector, alternating treatment order and first,
middle and last positions. The second process reverses all orderings.
[unique_summary.py](unique_summary.py) checks dimensions, timing bounds,
position and pair completeness before reporting sums.

## Initial implementation A/B

The separate duplicate arms repeated expensive selectors. With
`li:has(...)` under 1000 rows the three checks took 25542.80 ms
versus 10326.71 ms for ordinary reads over 36 pairs. All 36 regressed.
Main thread work grew from 9119.17 to 24092.04 ms. The same addresses
resolved from the heading instead saved 6.13% across all three checks
(2572.00 → 2414.31 ms). Do not ship the separate-arm strategy.

The first implementation passed 2457 tests in 1102.42 s with 4 Windows
skips, 1 intentional parameter-ID warning, 5 headless examples in 8.60 s
and 1 opt-in failure demo skipped. Assertion and SPA probes passed.
Artifacts in ignored `outputs/s8147-20261221` include `before.log`,
`first.log`, `second.log`, `third.log`, `assertion.log`, `spa.log`,
`all147.log`, `ex147.log`, `unique-{a,b}.{log,jsonl}` and `summary-ab.log`.

## Single traversal C/D

Replace the repeated address resolution in `8d1d7e6` with a guard per
declared scope inserted as the locator is built. Every poll starts
with an empty result that resets one number in the isolated selector
world. The other arm traverses the actual address. Depth must decrease
from the outermost scope to the field. A second node at any depth raises
before text or layout filtering. No DOM nodes, strings or successful
observations are cached. The frame path is shared and live. Tracing,
short waits and regular polling share one deadline including setup.

Wall times in ms are sums over 36 pairs per cell in C/D. Task savings
cover all three checks. Compare only within pairs, since A/B ran under
a different host load.

| Row selection | Rows | Ordinary text → unique | Saved | All three before → after | Saved | Faster pairs | Task saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `li:has` | 1 | 510.99 → 391.06 | 23.47% | 1376.66 → 1270.17 | 7.73% | 30/36 | 8.10% |
| `li:has` | 50 | 606.33 → 458.85 | 24.32% | 1614.88 → 1420.39 | 12.04% | 26/36 | 17.86% |
| `li:has` | 1000 | 5590.15 → 4332.76 | 22.49% | 11299.06 → 10255.71 | 9.23% | 28/36 | 9.63% |
| Heading | 1 | 491.44 → 389.03 | 20.84% | 1363.97 → 1252.24 | 8.19% | 29/36 | 6.96% |
| Heading | 50 | 545.75 → 423.33 | 22.43% | 1447.00 → 1311.86 | 9.34% | 25/36 | 9.09% |
| Heading | 1000 | 1204.63 → 974.73 | 19.09% | 3233.83 → 2798.61 | 13.46% | 25/36 | 20.35% |

Both orders saved wall time in all six groups. All 432 timed triplets
retained the same claims and outcomes. Extra click controls in each
process detected stale neighbor updates as failed, and duplicate rows
or fields as inconclusive at the bound Ready step. All four race
controls in C/D reproduced the false positive on the ordinary path
and stopped on depth 1 with the new option. This is a ready-read
measurement on a synthetic fixture. It cannot predict suite duration.

## Verification and reproduction

Use a fresh output directory and separate processes. The first block
records the initial controls and A/B at `8d1d7e6`, with the historical
red run against the preceding API. The second uses the final single
traversal. All controls use synthetic data. Unit tests cover the original
clock boundary plus resets after repeated polls, failed checks and new
role scopes. The last targeted run passed 87 tests in 19.43 s. The live
assertion gate measured ordinary bound text at 7.87/10.82 ms p50/p95
and delayed text at 42.37/46.91 ms. SPA fill measured 10.11/13.41 ms
and the mutation response took 37.29 ms. At `c2c4ee1`, the full suite
passed 2461 tests in 1545.46 s. Four Windows skips covered unavailable
file and directory link privileges and two process semantics cases.
One expected warning was for a parameter ID in a negative control.
Five headless examples passed in 21.89 s. The intentional demo failure
was skipped. CPU utilization samples during the suite reached 87%.
The two full-suite durations are not paired performance estimates.

```powershell
$z='D:/Projects/testence-s873/outputs/s8147-20261221'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-21/visibility-window'
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/before" tests/test_unique_text.py -x --tb=short *> "$z/before.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/first" tests/test_unique_text.py --tb=short *> "$z/first.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/second" tests/test_ui_action_windows.py tests/test_unique_text.py tests/test_text_wait_budget.py tests/test_ui_policy.py --tb=short *> "$z/second.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/third" tests/test_unique_text.py --tb=short *> "$z/third.log"
uv run --no-sync python "$d/unique.py" "$z/unique-a.jsonl" *> "$z/unique-a.log"
uv run --no-sync python "$d/unique.py" "$z/unique-b.jsonl" --reverse *> "$z/unique-b.log"
uv run --no-sync python "$d/unique_summary.py" "$z/unique-a.jsonl" "$z/unique-b.jsonl" *> "$z/summary-ab.log"
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all147" --tb=short *> "$z/all147.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex147" --tb=short *> "$z/ex147.log"

uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/single" tests/test_unique_text.py -x --tb=short *> "$z/single.log"
uv run --no-sync python "$d/unique.py" "$z/unique-c.jsonl" *> "$z/unique-c.log"
uv run --no-sync python "$d/unique.py" "$z/unique-d.jsonl" --reverse *> "$z/unique-d.log"
uv run --no-sync python "$d/unique_summary.py" "$z/unique-c.jsonl" "$z/unique-d.jsonl" *> "$z/summary-cd.log"
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/single2" tests/test_unique_text.py tests/test_text_wait_budget.py --tb=short *> "$z/single2.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/visibility-window
uv run --no-sync mypy src scripts
uv run --no-sync python bench/assertion_latency.py *> "$z/assertion-b.log"
uv run --no-sync python bench/spa_latency.py *> "$z/spa-b.log"
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all147b" --tb=short *> "$z/all147b.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex147b" --tb=short *> "$z/ex147b.log"
```
