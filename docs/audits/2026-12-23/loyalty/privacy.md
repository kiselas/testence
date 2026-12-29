# S8-219 · Context-specific faults and valid but misplaced probes

23 December 2026. Windows RU, Chromium, Playwright 1.62.0, single worker.
Testence based on 5a3b89b with [S8-218](scope.md). NextDish isolated
application 04f436f9, frontend tree da400a5d, tests 5c09faad on
codex/nextdish-testence-local. No CI or application changes.

## CORE-301

Use tests_e2e/testence/LOYALTY.md for the exact commands and
specs/loyalty-privacy.md for the 33 required assertions. The same
synthetic guest enrolls in two venues on separate 390 × 844 Chromium
contexts, using two real local OTP challenges. Marketing starts enabled
by deliberate checkbox clicks. CORE-295 still detects late consents.
Withdrawal is tenant-specific. Deletion is global. Before the irreversible
second step the test requires the expected disposable local account.
Two more contexts with different operators submit photos of the original
QR codes through the UI before and after deletion. Both authenticated
lookups resolve to the right card before deletion and are rejected
afterwards. Each guest sees the login form again. The database guard
retains the original row ID for inspection even after phone anonymization.

| Run | pytest s | Assurance |
| --- | ---: | --- |
| 404 | 12.60 | verified, 33/33 |
| 405 | 11.56 | violated, only loyalty.ru.core-301.logout |
| 406 | 12.32 | verified, 33/33 |
| 407 | 7.16 | CORE-297 verified, 29/29 |
| 408 | 7.19 | CORE-299 verified, 35/35 |
| 409 | 3.78 | CORE-314 verified, 14/14 |

404–406 each produced 129 distinct steps, 19 UI and 14 custom
observations. In 405 a real 401 and the login form remained intact,
but the second device displayed the stale card number. The independent
check caught it. The comparison is diagnostic. The OTP budget for the
third enrollment pair required another 731522 ms at 01:57 local.
Ran the fresh Testence regression during this interval, then rechecked
the budget before 406 without resetting it. The three deleted identities
were inactive, six cards closed, eighteen consents revoked and six
closure events retained. The other three synthetic guests were deactivated
by ordinary teardown. No claim about backup retention or external logs.

## A green account test with a separate analytics defect

The main session reported a 422 on the menu event batch in all three
runs. Early investigation without enrollment found a 202 on ordinary
menu load and a 422 on both mobile loyalty entries. Reproduce from
tests_e2e/testence on the live stand with
`uv run --no-project --python $tv python -m stand.probe_loyalty_events`.
Exit 1 is the current defect. Four clean contexts reached the phone form.
Both desktop banners yielded 202 with three accepted events. Both mobile
More paths yielded 422 at body.events[2], loyalty_open. The client
sends menu_more, absent from the allowed discovery sources. Also confirmed
the mismatch in source at main 74851da4, without running that revision.
NextDish backlog ND-062 tracks the rejected batch. Testence verification
only covers declared claims. The current signal file is limited to the
main engine. It does not prove that the other three sessions were clean.

Next experiment: collect sanitized per-role method, route template,
status and step before sibling teardown. Plant a 422 only on a sibling
while the main role succeeds. Distinguish an expected 401 after deletion
from an unexpected 422. Require exact attribution, no raw request or
response bodies, no query strings and no role cross-talk or silent
whitelisting. Measure time per case and receipt size.

## Scope follow-up

With the first scope implementation ten swaps among valid IDs, routes
and role variables passed the existing registry. The new independent
loyalty requirements in stand/loyalty_scope.py reject all ten. Run
`uv run --no-project --python $tv python -m pytest --noconftest -p no:testence -p no:cacheprovider stand/check_scope.py stand/check_loyalty_scope.py -q --basetemp=.local/tmp/nd058-scoped-219c --tb=short`.
35 passed. The privacy fixture also passed 54 offline controls.
`uv run --no-project --python $tv python registry.py --prepare .local/nd058-219-readiness --read-only --scoped`
prepared 90 plans in 6.45 s. Receipt verification covered 159 scenarios,
234 GETs and 720 environment checks. This single run is separate from
the five pairs measured on 89 plans. All 1688 harness checks passed in
6.80 s. Collected 159 UI tests in 6.44 s. No full 159-case replay yet.

## Handoff

NextDish runs/nd058-404 through 409, .local/nd058-*-inspect.json and
.local/signals. Testence outputs/s8155-20261221 contains cycle-404.json,
events219c.log, results219b.log, results219c.log, scoped219a through c
logs, 219-ready.log, harness-219.log and collect219.log. Servers and three
ND-058 containers stopped. Repeat the four entry paths after ND-062.
Next RU P0 CORE-322 covers preview, cancellation, rejection and expiry.
Use separate pending requests for terminal actions. Keep the two-device
PIN scenarios as distinct proof.
