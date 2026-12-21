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

## Implementation and controls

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
