# NextDish · loyalty, effective controls and QR capture

[S8-222](row.md) compares four engine reads with simultaneous row conditions.

[S8-221](limits.md) verifies four roles and preserves a real failure under a control.

[S8-220](signals.md) measures opt-in diagnostics on two Chromium contexts.

[S8-219](privacy.md) covers four sessions, lost mobile events and swapped dependencies.

[S8-218](scope.md) measures scoped preparation across five pairs of 89 plans.

[S8-217](reward.md) covers reward redemption, button readiness and a local DOM probe.

[S8-214–216](spend.md) covers guest confirmation across two contexts,
scanner setup, offline file checks and report export time.

[S8-213 · Scanner, media teardown and setup time](scanner.md) covers CORE-296.

22–23 December 2026. Windows 11, Python 3.13.11, Chromium 151.0.7922.34,
Playwright 1.62.0, local RU, one worker. Testence 9ae38dc1. NextDish
application 04f436f9, frontend tree da400a5d. Tests at 15fb0de9 on
codex/nextdish-testence-local. See tests_e2e/testence/LOYALTY.md for
replays, synthetic probes and controls. No release or CI changes.

## S8-210 · Check what the negative control changed

CORE-295 requires selecting the two mandatory consents before the code
request. The public menu shows zero checkboxes until the next screen.
The separate required DOM check `loyalty.ru.core-295.before` failed.
Continue the registration with synthetic data under that recorded violation.
The code comes from the test-only display following a real browser click.
Neither phone nor code is used as an assertion value. Check the browser
submission pair, console arguments, request and navigation URLs, guest
cookie, restored UI, card number, rendered QR and fresh PostgreSQL state.
The exact ID, version, enrollment, balance, consent purposes and one ledger
entry survive an actual reload. After the test, disable the isolated guest
and advance its session version.

nd058-356 reached 31 checks in 5.57 s. Added an explicit selection proof
bound to the two UI clicks. In 357 (14.91 s) s24 also failed because the
selector looked for unchecked required inputs, including the code field.
Narrow the field type to checkbox. The early and late form fixtures each
exercise four choices. In 358 and 359 (4.99 / 5.80 s) the attempted QR
control did not produce the expected delta. A brightness filter on the
already black transparent SVG left the payload readable. A failing
execution and the intended control name would have given false confidence.

Now require a readable original and an independently recognized foreign ID
on the displayed replacement, then compare those pixels to the expected
guest. Reject a control that never changed the target, an already broken
original or a recovery with altered evidence. The 26 Chromium and decoder
checks include a previously missed nested console argument and a phone
with form-encoded spaces. No raw screenshots or contact data in this audit.
The labelled examples do not cover every encoding.

## S8-211 · Why the same crop gives different pixels

In nd058-360, reading a rendered card twice took 172.0 and 103.9 ms
including cookie checks. [capture.py](capture.py) measures capture plus
decode only. It alternates locator and cropped page shots on a synthetic
134 CSS pixel image in a 390 by 844 viewport. Each series has 108 pairs,
12 per cell across DPR 1, 1.25, 2 and three placements (integer, fractional,
fractional with 911 px requested scroll). One third show a correct QR, one
third another valid QR and one third an opaque cover. Compare every RGBA
pixel, size, scroll, density and decoded outcome. The locator is the reference.

| Candidate | Locator total ms | Crop total ms | Less time | Different pairs |
| --- | ---: | ---: | ---: | ---: |
| Page clip with unrounded bounds | 8605.59 | 6048.20 | 29.72% | 72 |
| Outward rounding and bounds checks | 8695.63 | 6001.83 | 30.98% | 0 |
| Same plus interval observation | 8446.85 | 6433.94 | 23.83% | 0 |

All three had zero wrong decode results on static samples and no scroll
or density changes. The raw clip failed pixel equivalence. The installed
driver's coreBundle.js lines 20522, 21281 and 37181 explain the difference.
An element capture rounds the enclosing document edges outward with a
0.001 CSS pixel tolerance. The page path uses a viewport offset and integer
size. Apply the same edge rounding in document coordinates and translate
back to the viewport before cropping. Local bundle SHA-256
`3258D1CF334C6AFC95F22AA9C292436CB976B391E0437F1359C83B84F0CB9D66`.

**Moving target.** Leave a copy of the correct QR at the old location
and move the actual target with a foreign QR. The old rectangle decodes
successfully at all three densities. Checking position afterwards rejects
the move. Returning the same node before that check fools both position
and identity checks. In the watched series a MutationObserver catches
the intervening changes at each density. Refuse offscreen crops before
capture. Do not retry an uncertain observation.

Keep locator.screenshot in actual tests. The experiment has no proof for
iframes, zoom, animated transforms, stylesheet-only changes, cropping at
the viewport edge or unrelated rendering activity. Watching the complete
document could reject unrelated updates. Next run those adversarial cases
with masks and measure refusal rates on a live, updating page. Do not ship
a generic shortcut on this evidence. The table gives no suite-wide estimate.

## Reproduction

In tests_e2e/testence after the local QR dependency setup from LOYALTY.md,
use the installed Testence environment and the audit scripts in this tree.
The first two timing runs preceded the added move-and-return challenge,
which runs outside the timing loop. Use a fresh process for each series.

```powershell
$fw='D:/Projects/testence-s873'
$tv="$fw/.venv/Scripts/python.exe"
$audit="$fw/docs/audits/2026-12-23/loyalty"
$env:PYTHONPATH="$pwd;$(Resolve-Path .local/qr)"
uv run --no-project --python $tv python "$audit/capture.py" --rounds 12
uv run --no-project --python $tv python "$audit/capture.py" --rounds 12 --raw
uv run --no-project --python $tv python "$audit/capture.py" --rounds 12 --watch
```

Local timing summaries in Testence outputs/s8155-20261221/qr-211.log,
qr-211-raw.log and qr-211-watch.log. The earlier unscrolled pilot in
qr-210.log had 36 pixel differences in 72 pairs.

## S8-212 · OTP window and cost of preparation

The local limiter extends its 900 s window on each submission. It allows
five code requests and twenty verifications per IP. Each guest gets a new
synthetic phone. stand/loyalty_window.py reads the two existing IP budgets
without changing them, waits only if the entire requested group would not
fit, then checks again. It cannot reserve slots against concurrent actors.
The first five runs used all five requests. Before 361 the remaining delay
was 842,473 ms. Before the last group of three, the delay was zero even with
two requests in the current window. A full reset wait would have been
unnecessary. Do not equate time spent on other work during this window
with a reduction in test execution time.

| CORE | IDs | pytest s | Total / bound UI per run | Assurance | Additional failing control assertion |
| --- | --- | --- | --- | --- | --- |
| 295 | 360 / 361 / 362 | 5.26 / 5.48 / 4.80 | 32 / 19 | violated / violated / violated | reload.identity |
| 314 | 363 / 364 / 365 | 4.13 / 4.89 / 4.08 | 14 / 8 | verified / violated / verified | clear |

All required checks reached. CORE-295 remains red on before. Counting
only the 19 successful UI bindings would hide its required custom proof,
which checks visible controls and the absence of an early request together.
CORE-314 verifies the visible response to controlled program 503, one
user retry against the real server, then program 404 and archive 401.
Verify both real 200s, the restored card, clean failure states and the
absence of an extra submission. An available archive is a different
scenario (CORE-317). A correct error message cannot excuse a visible stale
card number. Both cycles retained only the intended added failure and
restored the original outcomes. The first review command exits 1 because
the baseline has a defect.

**Readiness.** The first 85 plans (154 cases) took 47.785 s. With both
loyalty cases the 86 plans took 48.092 s for 155 cases. The latter is a
serial run with all 28 configured checks per plan. [costs.py](costs.py)
verifies the receipts against the complete configuration and current plans
before attributing time. Counts and durations from the latter run follow.

| Probe | Mapped to that plan | Other configured checks |
| --- | ---: | ---: |
| HTTP | 113 / 1,747.4 ms | 1,779 / 44,756.2 ms |
| Environment | 58 / 0.0 ms | 458 / 0.3 ms |

This is a cost breakdown. A check outside a plan's scenario mapping might
still be a project-wide prerequisite. Do not omit any today. Next test an
explicit split between mandatory global checks and plan-specific checks,
with review of every assignment and full-project validation. A missing
mapping, unknown check, stale receipt or failed global prerequisite must
block the scenario. Keep the existing default and fresh reads. Compare
five paired fresh processes and report total wall time and false agreement
on deliberately broken dependencies before proposing an opt-in change.

### Commands and local evidence

Use the PowerShell paths in Reproduction, local stand and credentials
from NextDish LOYALTY.md. Substitute a fresh directory on repeat.

```powershell
uv run --no-project --python $tv python registry.py --prepare .local/nd058-212-readiness --read-only
uv run --no-project --python $tv python "$audit/costs.py" .local/nd058-212-readiness
uv run --no-project --python $tv python -m stand.review_cycle runs/nd058-360 runs/nd058-361 runs/nd058-362 specs/loyalty-guest.md loyalty-qr loyalty.ru.core-295.reload.identity
uv run --no-project --python $tv python -m stand.review_cycle runs/nd058-363 runs/nd058-364 runs/nd058-365 specs/loyalty-load.md loyalty-stale loyalty.ru.core-314.clear
```

The two local diagnostics are in Testence outputs/s8155-20261221 under
cycle-360.json and cycle-363.json. NextDish runs/nd058-N/run.jsonl and
.local/nd058-N-inspect.json remain local. The 1,505 offline checks excluding
the kitchen environment check passed in 9.97 s. Collection took 7.83 s
for 155 browser tests. No combined 155-test replay. Last run nd058-365.
The final separate database audit counted 10 deactivated guests, 10 cards,
20 required consents and zero marketing consents across rehearsals and
final runs. All three containers stopped. Repeat CORE-295 after fixing
the consent order. CORE-296 still needs the operator, HTTPS and camera path.
